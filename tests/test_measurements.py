"""Dane w testach są syntetyczne i nie opisują zbudowanego robota."""

from pathlib import Path

import numpy as np
import pytest

from host.config import load_config
from host.ui.telemetry import HEADER
from tools import gripper_report as grip
from tools import power_report as power

DOCS = Path(__file__).parents[1] / "docs"


def recording(tmp_path, offset=3.4, rate=100):
    """Ruch podstawy, ramienia i chwytaka oraz prąd z zegara spóźnionego o offset."""
    t = np.arange(0, 20, 0.05)
    q = np.tile([90.0, 75, 110, 90, 90, 90], (len(t), 1))
    q[:, 0] += np.interp(t, [2, 4], [0, 40])
    q[:, 1] += np.interp(t, [6, 7.5], [0, 20])
    q[:, 5] += np.interp(t, [10, 11], [0, -60])
    q[:, 5] += np.interp(t, [15, 15.5], [0, 60])
    lines = [";".join(HEADER)]
    for i, (time, row) in enumerate(zip(t, q)):
        shown = [""] * 6 if i == 7 else [f"{v:.3f}" for v in row]
        lines.append(
            ";".join([f"{time:.3f}", "USB", "0", "", "", "5", "", *map(str, row), *shown, *[""] * 6])
        )
    motion = tmp_path / "studio.csv"
    motion.write_text("\n".join(lines), encoding="utf-8-sig")
    clock = np.arange(0, 22, 1 / rate)
    speed = np.abs(np.gradient(np.column_stack([np.interp(clock - 1, t, a) for a in q.T]), 1 / rate, axis=0))
    amps = 0.4 + speed @ [0.05, 0.1, 0.1, 0.05, 0.02, 0.01]
    path = tmp_path / "prad.csv"
    rows = [
        f"{c + offset - 1:.4f};{a:.3f};{5.1 - 0.1 * a:.3f}".replace(".", ",") for c, a in zip(clock, amps)
    ]
    path.write_text("czas_s;prad_A;napiecie_V\n" + "\n".join(rows), encoding="utf-8")
    return path, motion


def test_current_is_assigned_to_motion(tmp_path):
    current, motion = recording(tmp_path)
    data, (time, angles) = power.read_power(current), power.read_motion(motion)
    assert len(time) == 399  # wiersz bez pozycji z Uno pominięto
    offset, match = power.align(data, time, angles)
    assert offset == pytest.approx(-3.4, abs=0.05) and match > 0.9
    result = power.by_phase(data, time, angles, offset, load_config().gripper.direction)
    assert set(result) == {"postój", "podstawa", "ramię", *power.JAWS}
    assert result["podstawa"]["srednia_A"] == pytest.approx(1.4, abs=0.05)
    assert result["ramię"]["srednia_A"] == pytest.approx(0.4 + 20 / 1.5 * 0.1, abs=0.05)
    assert result["podstawa"]["czas_s"] == pytest.approx(2, abs=0.1)
    assert result["chwytak • zamykanie"]["czas_s"] == pytest.approx(1, abs=0.1)
    assert result["postój"]["min_V"] > result["podstawa"]["min_V"]


def test_unrelated_current_is_refused(tmp_path, capsys):
    current, motion = recording(tmp_path)
    noise = np.random.default_rng(0).uniform(0.4, 0.5, 2000)
    current.write_text(
        "czas_s;prad_A\n" + "\n".join(f"{i / 100};{v}" for i, v in enumerate(noise)), encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        power.main(["--prad", str(current), "--ruch", str(motion)])
    assert "Podaj --przesuniecie" in capsys.readouterr().err


def test_power_verdicts(tmp_path, capsys):
    checks, labels = power.read_sheet(DOCS / "pomiary_elektroniki.csv")
    assert not power.ready(checks, labels) and {c.verdict for c in checks} == {"brak pomiaru"}
    current, _ = recording(tmp_path)
    sheet = tmp_path / "arkusz.csv"
    head = ";".join(power.SHEET)
    good = "model;serwo K0;MG946R;;;;\nprąd;szczyt;5,5;;6;Joy-IT;\ntemperatura;K1;40;;60;karta;\n"
    sheet.write_text(f"{head}\n{good}", encoding="utf-8")
    assert power.main(["--prad", str(current), "--arkusz", str(sheet)])
    assert "kwalifikacjami" in capsys.readouterr().out
    assert not power.main(["--arkusz", str(sheet)])
    for change in (("5,5", "6,5"), ("5,5", ""), (";60;", ";;"), ("MG946R", "")):
        sheet.write_text(f"{head}\n{good.replace(*change)}", encoding="utf-8")
        assert not power.main(["--prad", str(current), "--arkusz", str(sheet)])
    assert power.Check("a", 5.0, 4.8, 6.0, "").margin == pytest.approx(0.2)


@pytest.mark.parametrize(
    "text", ["czas_s;prad_A\n" + "1;2\n" * 12, "czas_s;x\n" + "1;2\n" * 12, "czas_s;prad_A\n1;1\n"]
)
def test_bad_power_file(tmp_path, text):
    path = tmp_path / "x.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        power.read_power(path)


def test_opening_and_hysteresis():
    points = [("zamykanie", a, 47.5 + (a - 90) * 0.5) for a in (150, 120, 90, 60)]
    points += [("otwieranie", a, 47.5 + (a - 90) * 0.5 - 0.8) for a in (60, 90, 120, 150)]
    r = grip.opening(points)
    assert (
        r["mm_na_stopien"] == pytest.approx(0.5)
        and r["kierunek"] == 1
        and r["mm_przy_90"] == pytest.approx(47.1)
    )
    assert r["histereza_mm"]["srednia"] == pytest.approx(-0.8)


def test_sensor_curve():
    a, b = 4.0, 1.3
    force = np.array([0.5, 1, 2, 4, 8])
    ratio = (force / a) ** (1 / b)
    adc = 1023 * ratio / (1 + ratio)
    r = grip.sensor([("", f, v) for f, v in zip(force, adc)] + [("", 0.1, 0)])
    assert (r["a_N"], r["b"], r["pominiete"]) == (pytest.approx(a), pytest.approx(b), 1)
    assert grip.force(r, adc) == pytest.approx(force)
    assert np.isnan(grip.force(r, [5, 1020])).all()
    with pytest.raises(ValueError):
        grip.sensor([("", f, 900 - 50 * f) for f in force])


def test_success_interval():
    r = grip.success([("", i, 1) for i in range(10)])
    assert r["skutecznosc"] == 1 and r["przedzial_95"] == [pytest.approx(0.7225, abs=1e-3), 1.0]


def test_versions_are_kept(tmp_path):
    sheet = tmp_path / "p.csv"
    rows = [f"proba;jenga;;{i};{int(i != 3)};" for i in range(6)] + [
        f"montaz;jenga;;{x};{y};" for x, y in ((0, 0), (0.3, 0), (0, 0.3))
    ]
    sheet.write_text(";".join(grip.SHEET) + "\n" + "\n".join(rows), encoding="utf-8")
    base = tmp_path / "wyniki"
    for _ in range(2):
        grip.main([str(sheet), "--baza", str(base)])
    files = sorted(p.name for p in base.iterdir())
    assert files == ["jenga_v001.json", "jenga_v002.json"]
    record = grip.latest(base, "jenga")
    assert (
        record["wersja"] == 2
        and record["wyniki"]["proba"]["udane"] == 5
        and grip.latest(base, "adaptacyjny") is None
    )
    path = base / files[0]
    path.write_text(path.read_text(encoding="utf-8").replace('"udane": 5', '"udane": 6'), encoding="utf-8")
    with pytest.raises(ValueError, match="zmieniono"):
        grip.load(path)


def test_blank_gripper_sheet():
    with pytest.raises(ValueError, match="żadnego wyniku"):
        grip.read(DOCS / "pomiary_chwytaka.csv")


@pytest.mark.parametrize(
    "row",
    ["proba;jenga;;1;2;", "inne;jenga;;1;2;", "prog;x;;1;2;", "prog;jenga;;a;2;", "rozwarcie;jenga;;1;2;"],
)
def test_bad_gripper_rows(tmp_path, row):
    path = tmp_path / "p.csv"
    path.write_text(";".join(grip.SHEET) + "\n" + row, encoding="utf-8")
    with pytest.raises(ValueError):
        grip.read(path)

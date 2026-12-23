from pathlib import Path
import re
import shutil
import zipfile

import numpy as np
import pytest
import yaml

from host.config import load_config
from host.simulation.assembly import mesh
from host.simulation.loads import springs
from tools.check_documents import ROOT, check, purchases, small_parts
from tools.load_budget import main, power_report


def test_documents_match_r7():
    assert not list(check())


def test_r7_total():
    rows = purchases(ROOT / "docs/Botland_R7.xlsx")
    assert len(rows) == 10
    assert sum(q * p for _, q, p in rows) == pytest.approx(676.70)


@pytest.fixture
def copy(tmp_path):
    for name in ("docs", "firmware"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("*.png", "*.pdf"))
    (tmp_path / "host").mkdir()
    for name in ("README.md", "host/config.yaml"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    return tmp_path


@pytest.mark.parametrize(
    "name,old,new",
    [
        ("docs/07_kosztorys.md", "| 2 | 99,90 zł", "| 3 | 99,90 zł"),
        ("docs/07_kosztorys.md", "**676,70 zł**", "**676,00 zł**"),
        (
            "docs/02_bom.md",
            "| 10 | Kradex Z2A W, wentylowana 178 × 147 × 90 mm | 1 | 19,90 zł | 19,90 zł |\n",
            "",
        ),
        ("docs/kompletacja.csv", "Zakupy;Cytron Maker Uno;1;", "Zakupy;Cytron Maker Uno;2;"),
        ("docs/schemat_polaczen.svg", "SERWO 3: MG946R", "SERWO 3: MG945"),
        ("docs/05_elektronika.md", "| 0 | Podstawa | MG946R |", "| 0 | Podstawa | MG945 |"),
        ("docs/05_elektronika.md", "5 V, 18 A) przez", "5 V / 4 A) przez"),
        ("host/config.yaml", "supply_a: 18.0", "supply_a: 4.0"),
        ("host/config.yaml", "switch_a: 20.0", "switch_a: 16.0"),
        ("host/config.yaml", "driver_a: 6.0", "driver_a: 5.0"),
    ],
)
def test_mismatch_is_reported(copy, name, old, new):
    path = copy / name
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")
    assert any(issue.startswith((name, "docs/schemat")) for issue in check(copy))


def edit_sheet(path, number, old, new):
    with zipfile.ZipFile(path) as z:
        parts = {name: z.read(name) for name in z.namelist()}
    name = f"xl/worksheets/sheet{number}.xml"
    assert parts[name].count(old) == 1
    parts[name] = parts[name].replace(old, new)
    with zipfile.ZipFile(path, "w") as z:
        for part, data in parts.items():
            z.writestr(part, data)


def test_changed_purchase_is_reported(copy):
    price = b'<x:c r="D3" s="14" t="n"><x:v>99.9</x:v>'
    edit_sheet(copy / "docs/Botland_R7.xlsx", 1, price, price.replace(b"99.9", b"89.9"))
    assert any("Botland_R7" in issue for issue in check(copy))


def test_small_part_price_can_be_filled(copy):
    empty = b'<x:c r="C4" s="22" />'
    edit_sheet(copy / "docs/Botland_R7.xlsx", 2, empty, b'<x:c r="C4" s="22" t="n"><x:v>0.5</x:v></x:c>')
    assert list(check(copy)) == []


def test_power_limit_is_weakest_element():
    power = load_config().power
    assert power.weakest == ("zacisk Motorino", 6.0)
    assert "zapas +0.00 A • w granicy" in power_report(power, [1] * 6)
    assert "zapas -0.30 A • PRZEKROCZENIE" in power_report(power, [1.5, 1.5, 1.5, 1, 0.4, 0.4])
    assert "Brak pomiaru" in power_report(power)
    for bad in ([1] * 5, [-1, 0, 0, 0, 0, 0], [float("nan")] * 6):
        with pytest.raises(ValueError):
            power_report(power, bad)


def test_budget_reads_limit_from_yaml(tmp_path, capsys):
    raw = yaml.safe_load((ROOT / "host/config.yaml").read_text(encoding="utf-8"))
    raw["power"]["driver_a"] = 25.0
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    main(["--config", str(path), "--currents", "3", "3", "3", "3", "3", "3"])
    assert "ogranicza zasilacz: 18 A" in capsys.readouterr().out


@pytest.mark.parametrize(
    "section",
    ["supply_a: 0", "driver_a: .nan", "voltage_v: 12", "switch_a: -1", "current: 4", "driver_a: x"],
)
def test_bad_power_section(tmp_path, section):
    path = tmp_path / "config.yaml"
    path.write_text("power:\n  " + section + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_old_configuration_without_power(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("filter:\n  ema_alpha: 0.5\n", encoding="utf-8")
    assert load_config(path).power == load_config().power


def test_spring_document_matches_model_and_stl():
    text = (ROOT / "docs/45_kompensacja.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| (\d+)° \| ([\d,]+) mm \| ([\d,]+) N \| ([+−][\d,]+) kgf", text)
    assert len(rows) == 5
    for angle, *values in rows:
        length, force, moment = (float(v.replace(",", ".").replace("−", "-")) for v in values)
        model_length, model_moment = springs(float(angle))
        assert length == pytest.approx(model_length, abs=0.051)
        assert force == pytest.approx(1.86 + 0.1 * (model_length - 79.2), abs=0.0051)
        assert moment == pytest.approx(model_moment, abs=0.0051)
    # Print coordinates: the arm axis lies at Z 17, the shoulder axis at bracket Z 30.
    for name, x, z in (("ramie", 125, 17), ("wspornik_A", -15, 64), ("wspornik_B", -15, 64)):
        v = mesh(name).reshape(-1, 3)
        radius = np.hypot(v[:, 0] - x, v[:, 2] - z)
        assert (abs(radius - 2.25) < 0.01).sum() > 20, name


def test_startup_document_matches_configuration():
    cfg = load_config()
    text = (ROOT / "docs/46_rozruch.md").read_text(encoding="utf-8")
    assert ", ".join(f"{a:g}" for a in cfg.rest_angles) + "°" in text
    assert f"odstęp {cfg.firmware.startup_delay_ms} ms" in text
    assert f"{cfg.firmware.startup_delay_ms * 6 / 1000:g}".replace(".", ",") + " s" in text
    assert f"w ciągu {cfg.serial.watchdog_ms} ms" in text
    sketch = Path(ROOT / "firmware/arm_controller/arm_controller.ino").read_text(encoding="utf-8")
    order = ["OE_PIN, HIGH);\n  pinMode", "pwm.begin()", "setPWM(i, 0, 4096)", "OE_PIN, LOW)", 'F("READY")']
    places = [sketch.index(part) for part in order]
    assert places == sorted(places)
    assert "delay(" not in sketch  # serwa włącza po kolei arm_logic.h, dopiero po <R>


def test_small_parts_must_match_spreadsheet(copy):
    parts = dict(small_parts(ROOT / "docs/Botland_R7.xlsx"))
    assert parts["Śruba M3×18 + nakrętka"] == "1"
    assert parts["Śruba stożkowa M4×20 + nakrętka"] == "4"
    bom = copy / "docs/02_bom.md"
    bom.write_text(
        bom.read_text(encoding="utf-8").replace("| Śruba M3×6 | 4 |", "| Śruba M3×6 | 5 |"), encoding="utf-8"
    )
    assert any("Drobne" in issue for issue in check(copy))

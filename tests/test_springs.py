from dataclasses import replace
import math

import numpy as np
import pytest

from host.config import SpringConfig, SpringsConfig, load_config
from host.simulation.loads import springs
from host.simulation.springs import (
    NCM,
    dead_centre,
    hooks,
    moment,
    pair_moment,
    pull,
    turning_angle,
    twist,
)
from tools import measure_springs as sheet

ANGLES = np.arange(15, 151.0)
MODEL = SpringConfig()
OTHER = SpringConfig(80.5, 2.1, 0.115, (124, 3), (-16, 32.5))


def energy(angle, s):
    line = hooks(angle, s.arm_mm, s.bracket_mm)[1]
    stretch = np.hypot(line[..., 0], line[..., 1]) - s.free_mm
    return s.force_n * stretch + s.rate_n_mm * stretch**2 / 2


@pytest.mark.parametrize("spring", [MODEL, OTHER])
def test_moment_equals_energy_slope(spring):
    h = 1e-3
    slope = (energy(ANGLES + h, spring) - energy(ANGLES - h, spring)) / math.radians(2 * h)
    assert moment(ANGLES, spring) == pytest.approx(-slope / NCM, abs=1e-6)


def test_sides_are_independent():
    pair = SpringsConfig(MODEL, OTHER)
    assert pair_moment(ANGLES, pair) == pytest.approx(moment(ANGLES, MODEL) + moment(ANGLES, OTHER))
    assert springs(40, pair)[1] == pytest.approx(float(pair_moment(40, pair)))
    assert springs(40, pair)[0] == pytest.approx(max(pull(40, MODEL)[0], pull(40, OTHER)[0]))
    assert twist(ANGLES, SpringsConfig()).max() == 0 < twist(ANGLES, pair).min()


def test_loose_spring_does_not_push():
    loose = replace(MODEL, free_mm=100)
    length, force, _ = pull(ANGLES, loose)
    assert (force[length <= 100] == 0).all() and (length <= 100).any() and force[0] > 0


def test_turning_angle():
    assert turning_angle(SpringsConfig()) == pytest.approx(math.degrees(math.atan2(34, -15)))
    # A stronger symmetric spring moves nothing: the lever arm is zero there.
    strong = replace(MODEL, force_n=9)
    assert turning_angle(SpringsConfig(strong, strong)) == pytest.approx(turning_angle(SpringsConfig()))
    pair = SpringsConfig(MODEL, OTHER)
    angle = turning_angle(pair)
    ends = sorted(float(dead_centre(s.arm_mm, s.bracket_mm)) for s in (MODEL, OTHER))
    assert ends[0] < angle < ends[1]
    assert pair_moment(angle - 0.1, pair) > 0 > pair_moment(angle + 0.1, pair)


def test_configuration(tmp_path):
    assert load_config().springs == SpringsConfig()
    path = tmp_path / "config.yaml"
    path.write_text("springs:\n  a: {rate_n_mm: 0.2}\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg.springs.a.rate_n_mm == 0.2 and cfg.springs.b == MODEL and not cfg.springs.measured


@pytest.mark.parametrize(
    "text",
    [
        "c: {}",
        "a: {rate_n_mm: 0}",
        "a: {force_n: -1}",
        "a: {free_mm: .nan}",
        "a: {arm_mm: [1]}",
        "a: {arm_mm: 4}",
        "a: {arm_mm: [10, 0]}",
        "measured: tak",
        "a: 3",
        "a: {k: 1}",
    ],
)
def test_bad_section(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(f"springs:\n  {text}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def filled(tmp_path, noise=0.02, **changes):
    """Arkusz wypełniony syntetycznymi danymi o znanych parametrach. To nie jest pomiar ramienia."""
    rng = np.random.default_rng(3)
    rows = ["wielkosc;sprezyna;x;y;uwagi"]
    for side, s in (("A", MODEL), ("B", OTHER)):
        rows += [
            f"swobodna;{side};{s.free_mm};;",
            f"dopuszczalna;{side};{changes.get('limit', 160)};;",
            f"zaczep_ramie;{side};{s.arm_mm[0]};{s.arm_mm[1]};",
            f"zaczep_wspornik;{side};{s.bracket_mm[0]};{str(s.bracket_mm[1]).replace('.', ',')};",
        ]
        for length in (90, 100, 110, 120, 130, 136, 130, 120, 110, 100, 90):
            force = s.force_n + s.rate_n_mm * (length - s.free_mm) + rng.normal(0, noise)
            rows.append(f"sila;{side};{length};{force:.3f}".replace(".", ",") + ";")
        rows.append(f"rozstaw;{side};90;{float(pull(90.0, s)[0]) + changes.get('shift', 0):.1f};")
    path = tmp_path / "pomiar.csv"
    path.write_text("\n".join(rows), encoding="utf-8-sig")
    return path


def test_fit_recovers_known_parameters(tmp_path):
    optimize = pytest.importorskip("scipy.optimize")
    data = sheet.read(filled(tmp_path))
    pair, fits, notes = sheet.evaluate(data)
    assert not notes and pair.measured
    assert pair.a.force_n == pytest.approx(1.86, abs=0.03) and pair.b.rate_n_mm == pytest.approx(
        0.115, abs=0.001
    )
    length, force = np.array(data["B"]["sila"]).T
    params, cov = optimize.curve_fit(lambda x, f, k: f + k * (x - OTHER.free_mm), length, force)
    assert [fits["b"]["force_n"], fits["b"]["rate_n_mm"]] == pytest.approx(params, rel=1e-6)
    assert np.array(fits["b"]["covariance"]) == pytest.approx(cov, rel=1e-4)


def test_section_and_record_round_trip(tmp_path, capsys):
    out = tmp_path / "wynik.json"
    pair = sheet.main([str(filled(tmp_path)), "--json", str(out)])
    assert "measured: true" in capsys.readouterr().out
    config = tmp_path / "config.yaml"
    config.write_text(sheet.section(pair), encoding="utf-8")
    assert load_config(config).springs == pair == sheet.load(out)[0]
    out.write_text(
        out.read_text(encoding="utf-8").replace('"rate_n_mm": 0.', '"rate_n_mm": 1.', 1), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="nie zgadzają"):
        sheet.load(out)


def test_warnings_and_empty_sheet(tmp_path):
    notes = sheet.evaluate(sheet.read(filled(tmp_path, limit=130, shift=4)))[2]
    assert sum("limit 130" in n for n in notes) == 2 and sum("rozstaw" in n for n in notes) == 2
    with pytest.raises(ValueError, match="brak wyniku"):
        sheet.read(sheet.Path(__file__).parents[1] / "docs/pomiar_sprezyn.csv")


@pytest.mark.parametrize(
    "points",
    [[], [(90, 3)] * 6, [(70 + 5 * i, 1 + i) for i in range(6)], [(90 + 5 * i, 9 - i) for i in range(6)]],
)
def test_bad_points(points):
    with pytest.raises(ValueError):
        sheet.fit(points, 79.2)

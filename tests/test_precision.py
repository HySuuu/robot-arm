import numpy as np
import pytest

from host.config import load_config
from host.serial_link.link import SerialLink
from host.serial_link.protocol import format_frame
from host.simulation.assembly import assembly, contacts
from host.simulation.servo import command, ramp
from host.simulation.tower import feeder, route, slot
from tools.load_budget import budget


def test_protocol(tmp_path):
    p = tmp_path / "test.yaml"
    p.write_text("serial:\n  precise_angles: true\n", encoding="utf-8")
    cfg = load_config(p)
    assert SerialLink.from_config(cfg).precise
    assert not load_config().serial.precise_angles
    a = [55, 66.49, 104.80, 38.31, 90, 142.52]
    assert format_frame(a, precise=True) == "<Q5500,6649,10480,3831,9000,14252>"
    assert format_frame(a) == "<55,66,105,38,90,143>"
    with pytest.raises(ValueError):
        format_frame([np.nan] * 6, precise=True)


@pytest.mark.parametrize("precise", [False, True])
def test_pickup_pwm(precise):
    cfg = load_config()
    for row in route(cfg, feeder(), slot(0))[1:3]:
        parts, _, _ = assembly(command(row[1:], cfg, precise), cfg)
        assert not contacts(parts)
        assert min(parts[k][:, :, 2].min() for k in parts if k.startswith("szczeka")) >= 1


def test_ramp_and_ticks():
    cfg = load_config()
    assert command([90] * 6, cfg, True)[0] == pytest.approx((307 * 20000 / 4096 - 500) * 180 / 2000)
    rows = [[1, *([90] * 6)], [0.2, *([120] * 6)]]
    samples = np.array([a for _, a in ramp(rows, cfg, True, False)])
    assert len(samples) == 21
    assert np.all(abs(np.diff(samples, axis=0)) <= np.array(cfg.firmware.max_speed_deg_s) * 0.01 + 1e-6)
    assert samples[-1, 1] < 120


def test_mass_and_units():
    rows, base = budget()
    assert rows["ramie"][0] == pytest.approx(126.6, abs=0.1)
    assert budget(0.65)[0]["ramie"][0] == pytest.approx(99.16, abs=0.02)
    _, heavy = budget(masses={"klocek": 118})
    np.testing.assert_allclose(np.subtract(heavy, base), [5.5285, 3.5285, 1.7285])
    with pytest.raises(ValueError):
        budget(masses={"klocek": -1})

import pytest

from host.config import DEFAULT_CONFIG_PATH, load_config
from host.simulation.stability import margin
from host.simulation.tower import Block, Lift, feeder, slot
from tools.calibration import export
from tools.sync_config import sync_config


def test_support():
    assert margin([slot(i) for i in range(9)]) == pytest.approx(12.5, abs=0.001)
    assert margin([slot(0), slot(0)]) < 0
    assert margin([Block(0, 0, 0), Block(40, 0, 0, 15)]) < 0
    assert margin([Block(0, 0, 0), Block(0, 0, 90, 15)]) > 0
    assert margin([Block(i * 30, 0, 0, i * 15) for i in range(3)]) < 0


def test_rebound_and_missing_layer():
    cfg = load_config()
    for lower in ([], [slot(i).obstacle() for i in range(3)]):
        lift = Lift(cfg, feeder(), slot(3), placed=lower)
        _, b = lift.frame(lift.duration)
        assert b.impacts == 2
        assert bool(lift.success()) == bool(lower)
        assert b.center[2] == pytest.approx(22.5 if lower else 7.5)


def test_all_axes(tmp_path):
    out = tmp_path / "test"
    axes = [(85 + i, 550 + i, 2350 - i) for i in range(6)]
    export(DEFAULT_CONFIG_PATH, out, 0, axes=axes, fsr=(310, 150), direction=-1)
    cfg = load_config(out / "config.yaml")
    assert list(zip(cfg.rest_angles, cfg.firmware.pulse_min_us, cfg.firmware.pulse_max_us)) == axes
    assert cfg.gripper.direction == -1 and cfg.firmware.fsr_threshold == 310
    assert sync_config(out / "config.yaml", out / "config.h", check_only=True)
    for bad in [axes[:5], axes[:5] + [(0, 500, 2500)], axes[:5] + [(90, 900, 500)]]:
        with pytest.raises(ValueError):
            export(DEFAULT_CONFIG_PATH, tmp_path / "bad", 0, axes=bad)
        assert not (tmp_path / "bad").exists()

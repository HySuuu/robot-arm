from dataclasses import replace

import numpy as np
import pytest

from host.config import load_config

from .balance import Settings, analyze, grid, interval
from .inspection import torques


def test_torque_matches_reference():
    cfg = load_config()
    for q in (cfg.rest_angles, [5, 50, 100, 60, 90, 90], [180, 120, 110, 30, 90, 90]):
        r = analyze(cfg, q, Settings())
        assert np.allclose(np.abs(r["torque_kgf_cm"]), torques(q, cfg))


def test_load_boundary():
    cfg = load_config()
    s = Settings()
    r = analyze(cfg, cfg.rest_angles, s)
    low, high = r["interval_g"]
    assert low == 0 and high > 18
    assert analyze(cfg, cfg.rest_angles, replace(s, payload=high - 0.1))["state"] == "w zakresie"
    assert analyze(cfg, cfg.rest_angles, replace(s, payload=high + 0.1))["state"] == "moment"


def test_support():
    cfg = load_config()
    s = Settings(plate=1, base=0, inset=210, payload=2000)
    r = analyze(cfg, cfg.rest_angles, s)
    assert r["state"] == "podparcie" and r["restoring_nm"] < 0
    q = cfg.rest_angles.copy()
    q[0] = 0
    a = analyze(cfg, q, s)
    q[0] = 180
    b = analyze(cfg, q, s)
    assert a["center_mm"][1] == pytest.approx(-b["center_mm"][1])
    assert a["margin_mm"] == pytest.approx(b["margin_mm"])


def test_signed_interval():
    assert interval(np.array([-3.0]), np.array([1.0]), np.array([2.0]), [4], [-1]) == [1, 4]
    assert interval(np.array([3.0]), np.array([0.0]), np.array([2.0]), [4], [-1]) is None
    with pytest.raises(ValueError):
        Settings(plate=float("nan"))


def test_grid_cancel():
    with pytest.raises(InterruptedError):
        next(grid(load_config(), [], Settings(), lambda: True))

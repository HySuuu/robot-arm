import csv
import io

import numpy as np
import pytest

from host.config import load_config

from .balance import Settings, analyze
from .dynamics import derivatives, study


def test_rest_and_csv():
    cfg = load_config()
    q = cfg.rest_angles
    r = study(cfg, q, [q], [0.4])
    assert np.allclose(r.inertia, 0)
    assert np.allclose(r.static[:, 1:], analyze(cfg, q, Settings())["torque_kgf_cm"])
    assert r.factor == 1
    rows = list(csv.DictReader(io.StringIO(r.csv()), delimiter=";"))
    assert len(rows) == len(r.dt) and float(rows[0]["payload_g"]) == 18


def test_yaw_and_scaling():
    cfg = load_config()
    q = cfg.rest_angles
    r = study(cfg, q, [[140, *q[1:]], q], [0.4, 0.4], limits=(0.5, 10, 10, 5))
    assert r.factor > 1 and r.inertia[:, 0].min() < 0 < r.inertia[:, 0].max()
    t, m = r.series(r.factor)
    assert np.max(np.abs(m) / r.thresholds) == pytest.approx(1)
    assert t[-1] == pytest.approx(r.series()[0][-1] * r.factor)
    assert np.allclose(r.series(2)[1] - r.static, r.inertia / 4)
    with pytest.raises(ValueError):
        r.series(0.9)


def test_static_overload_and_pose():
    cfg = load_config()
    q = cfg.rest_angles
    r = study(cfg, q, [[115, 100, 120, 65, 90, 90]], [1], payload=65, limits=(5, 1, 1, 1))
    assert r.factor is None
    for i in range(0, len(r.q), 4):
        assert np.allclose(r.static[i, 1:], analyze(cfg, r.q[i], Settings(payload=65))["torque_kgf_cm"])


def test_irregular_intervals():
    v, a = derivatives(np.array([[0.0], [1.0], [5.0]]), np.array([1.0, 2.0, 2.0]))
    assert np.allclose(v[:, 0], [1, 2, 0])
    assert np.allclose(a[:, 0], [1, 2 / 3, -1])


def test_empty():
    cfg = load_config()
    with pytest.raises(ValueError):
        study(cfg, cfg.rest_angles, [], [])

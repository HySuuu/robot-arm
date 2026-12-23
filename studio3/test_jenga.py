import json

import pytest

from host.config import load_config
from host.simulation.physics import Material

from .jenga import build, capacity, orders


def test_orders():
    assert len(orders(0, 3)) == 6
    assert orders(1, 3)[0][0] == 4


def test_feeder():
    trials, data = build(load_config(), 2)
    assert data["completed"] == 2
    assert data["steps"][0]["slot"] == 2
    assert all(t.reserve > 0 and not t.reason for t in trials)
    assert data["steps"][0]["reserve_n"] > 0
    assert 0.176 < data["steps"][0]["peak_n"] < 0.24
    assert not trials[0].frames[0][2].lifted
    assert trials[0].frames[-1][2].lifted
    json.dumps(data, allow_nan=False)


def test_slip():
    _, data = build(load_config(), 1, Material(normal_n=0.01))
    assert data["completed"] == 0 and len(data["rejected"]) == 3
    assert data["steps"][0]["slipped"] and data["steps"][0]["reserve_n"] < 0
    assert data["steps"][0]["margin_mm"] is None
    json.dumps(data, allow_nan=False)


def test_support_limit():
    _, data = build(load_config(), 1, minimum=14)
    assert data["completed"] == 0 and data["steps"][0]["margin_mm"] == pytest.approx(12.5, abs=0.001)


def test_cancel_and_count():
    with pytest.raises(InterruptedError):
        build(load_config(), cancel=lambda: True)
    with pytest.raises(ValueError):
        build(load_config(), capacity(load_config()) + 1)

import numpy as np
import pytest

from host.config import load_config
from host.simulation.workbench import SHAPES, Obstacle

from .mechanics import audit_scene, wire_metrics
from .planner import Planner


def test_radius():
    length, radius = wire_metrics(np.array([[0.0, 0.0, 0.0], [1, 1, 0], [2, 0, 0]]))
    assert length == pytest.approx(2 * np.sqrt(2))
    assert radius == pytest.approx(1)


def test_cable_and_equipment():
    cfg = load_config()
    for pos, key in [((65, -44, 72), "wiazka"), ((-40, -73, 20), "wylacznik")]:
        obj = Obstacle(SHAPES[0], *pos, 6, 6, 6, 0)
        planner = Planner(cfg, [obj], margin=0, tooling=True)
        assert not planner.check(cfg.rest_angles)
        assert planner.hit[0].startswith(key)
        assert key in audit_scene(cfg, cfg.rest_angles, [obj])


def test_table_is_not_collision():
    cfg = load_config()
    obj = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 80, 0)
    assert Planner(cfg, [obj], tooling=True).check(cfg.rest_angles)


def test_cable_clearance():
    cfg = load_config()
    obj = Obstacle(SHAPES[0], 60, -45, 72, 6, 6, 6, 0)
    assert Planner(cfg, [obj], margin=0, tooling=True).check(cfg.rest_angles)
    assert not Planner(cfg, [obj], margin=5, tooling=True).check(cfg.rest_angles)

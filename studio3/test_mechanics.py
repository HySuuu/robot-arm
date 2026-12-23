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
    for pos, key in [((65, -44, 79), "wiazka"), ((-40, -73, 27), "wylacznik")]:
        obj = Obstacle(SHAPES[0], *pos, 6, 6, 6, 0)
        planner = Planner(cfg, [obj], margin=0, tooling=True)
        assert not planner.check(cfg.rest_angles)
        assert planner.hit[0].startswith(key)
        assert key in audit_scene(cfg, cfg.rest_angles, [obj])


def test_table_is_not_collision():
    cfg = load_config()
    obj = Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0)
    assert Planner(cfg, [obj], tooling=True).check(cfg.rest_angles)


def test_cable_clearance():
    cfg = load_config()
    obj = Obstacle(SHAPES[0], 60, -45, 79, 6, 6, 6, 0)
    assert Planner(cfg, [obj], margin=0, tooling=True).check(cfg.rest_angles)
    assert not Planner(cfg, [obj], margin=5, tooling=True).check(cfg.rest_angles)


def test_wire_slack():
    cfg = load_config()
    # Bez zapasu przeszkoda mija wiązkę, z zapasem 5 mm wchodzi w przestrzeń przewodu.
    obj = Obstacle(SHAPES[0], 60, -45, 79, 6, 6, 6, 0)
    assert Planner(cfg, [obj], margin=0, tooling=True).check(cfg.rest_angles)
    planner = Planner(cfg, [obj], margin=0, tooling=True, slack=5)
    assert not planner.check(cfg.rest_angles)
    assert planner.hit[0].startswith("wiazka") and planner.hit[1] == "Obiekt 1"
    with pytest.raises(ValueError):
        Planner(cfg, slack=-1)


def test_carried_brick_meets_cable():
    from host.simulation.assembly import assembly
    from host.simulation.wires import capsules

    from .checker import CollisionChecker, Load

    cfg = load_config()
    checker = CollisionChecker(cfg)
    q = Planner(cfg).ik([200, 0, 60], width=25)
    parts, tip, _ = assembly(q, cfg)
    starts, ends, _, names = capsules(parts.frames)
    middle = (starts + ends)[names.index("wiazka1") + 10] / 2
    brick = Load.grasp((middle, np.eye(3), np.array([1.0, 1, 1])), parts, tip)
    assert checker.pose(q) is None
    first, second = checker.pose(q, brick)
    assert first.startswith("wiazka") and second == "klocek"

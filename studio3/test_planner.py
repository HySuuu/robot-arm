import numpy as np

from host.config import load_config

from .planner import Planner, connect, curve, schedule


def test_rrt():
    def edge(a, b):
        return all(np.linalg.norm(x) > 10 for x in np.linspace(a, b, 50))

    path = connect([-30, 0], [30, 0], edge, ([-40, -40], [40, 40]), lambda a, b: np.linalg.norm(a - b))
    assert len(path) > 2 and all(edge(a, b) for a, b in zip(path, path[1:]))


def test_arc():
    arc = curve([1, 0, 0], [-1, 0, 0], [0, 1, 0], "arc")
    assert np.allclose(arc[12], [0, 1, 0])


def test_cycle():
    p = Planner(load_config())
    qs = p.pick([125, -85, 2], [125, 85, 2])
    assert qs[0][5] > qs[8][5] and np.allclose(schedule(p, qs, 25).samples[-1][1], qs[-1])


def test_real_detour():
    from host.simulation.assembly import overlap
    from host.simulation.workbench import SHAPES, Obstacle

    item = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 80, 0)
    p = Planner(load_config(), [item])
    rows = p.pick([125, -85, 2], [125, 85, 2])
    assert p.detour and not p.edge(rows[13], rows[-14])
    traj = schedule(p, rows, 25)
    for i, q, _ in traj.samples:
        assert not overlap(traj.held(i, q, p.cfg).box, p.boxes[0])
    assert np.allclose(traj.held(0, rows[0], p.cfg).box[0], [125, -85, 7.5])
    assert np.allclose(traj.held(len(rows) - 1, rows[-1], p.cfg).box[0], [125, 85, 7.5])
    assert traj.duration > 0 and traj.peak > 0


def test_limits_and_curve():
    import pytest

    from host.simulation.workbench import SHAPES, Obstacle

    cfg = load_config()
    p = Planner(cfg)
    a, b = [155, -85, 2], [155, 85, 2]
    control = [185, 0, 42]
    xyz = curve(a, b, control, "bezier")
    assert np.allclose(xyz[12], np.average([a, b, control], axis=0, weights=[1, 1, 2]))
    traj = schedule(p, p.path(curve(a, b)))
    assert np.max(abs(traj.xyz[:, 0] - 155)) < 0.2
    assert np.max(abs(traj.xyz[:, 2] - 2)) < 0.2
    for (_, q, t), (_, v, _) in zip(traj.samples, traj.samples[1:]):
        assert np.all(abs(np.subtract(v, q)) / t <= np.array(cfg.firmware.max_speed_deg_s) + 1e-5)
    with pytest.raises(ValueError):
        curve(a, b, a, "arc")
    with pytest.raises(ValueError):
        Planner(cfg, margin=-1)
    with pytest.raises(ValueError):
        p.ik([800, 0, 2])
    obj = Obstacle(SHAPES[0], 155, -85, 0, 20, 20, 50, 0)
    blocked = Planner(cfg, [obj])
    with pytest.raises(ValueError):
        blocked.pick(a, b)
    with pytest.raises(InterruptedError):
        list(Planner(cfg, cancelled=lambda: True).cloud(3))


def test_map_and_margin():
    from host.simulation.workbench import SHAPES, Obstacle

    cfg = load_config()
    obj = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 80, 0)
    p = Planner(cfg, [obj], margin=10)
    assert np.allclose(p.boxes[0][2], [22, 22, 50])
    samples = list(p.cloud(3))
    assert len(samples) == 189 and {bool(v) for _, _, v in samples} == {True, False}

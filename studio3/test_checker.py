"""Wspólna kontrola kolizji: ruch między próbkami, ładunek i pierwszy konflikt."""

import json

import numpy as np
import pytest

pytest.importorskip("fcl")

from host.config import load_config
from host.simulation.assembly import assembly, contacts
from host.simulation.clearance import Scene
from host.simulation.collision import box_contacts
from host.simulation.workbench import SHAPES, Obstacle

from .checker import FINE_MM, JAWS, CollisionChecker, CollisionError, Load, Track
from .planner import Planner, cargo, curve, schedule

CFG = load_config()
LIMITS = np.array(CFG.joint_limits, float).T


def wall():
    """Ściana 1 mm, którą szczęki mijają przy obrocie podstawy o 20°, i oba końce ruchu."""
    a = Planner(CFG).ik([200, 0, 30], width=25, roll=0)
    a, b = a.copy(), a.copy()
    a[0] -= 10
    b[0] += 10
    return Obstacle(SHAPES[0], 200, 0, 0, 60, 1, 50, 0), a, b


def test_travel_is_an_upper_bound():
    rng = np.random.default_rng(5)
    checker = CollisionChecker(CFG)
    for _ in range(60):
        a = rng.uniform(*LIMITS)
        b = np.clip(a + rng.uniform(-4, 4, 6), *LIMITS)
        first, second = assembly(a, CFG)[0], assembly(b, CFG)[0]
        # Koło zębate obraca się w miejscu, więc jego zęby nie zbliżają się do przeszkód.
        moved = max(np.linalg.norm(first[k] - second[k], axis=2).max() for k in first if k != "zebatka")
        assert moved <= checker.travel(a, b) + 1e-3
        assert moved <= checker.travel(a, b, checker.clearance(a)[1]) + 1e-3


def test_more_samples_for_longer_motion():
    checker = CollisionChecker(CFG)
    q = np.array([90.0] * 6)
    wrist, shoulder = q + [0, 0, 0, 12, 0, 0], q + [0, 12, 0, 0, 0, 0]
    # Ten sam kąt, ale bark przesuwa końcówkę dalej niż nadgarstek.
    assert checker.travel(q, shoulder) > 2 * checker.travel(q, wrist)
    assert checker.steps(q, shoulder) > checker.steps(q, wrist)
    assert checker.steps(q, shoulder) > checker.steps(q, q + [0, 6, 0, 0, 0, 0])
    with_box = CollisionChecker(CFG, [(np.array([400.0, 0, 20]), np.eye(3), np.ones(3))])
    assert with_box.steps(q, wrist) >= 24


def test_thin_wall_between_samples():
    item, a, b = wall()
    checker = CollisionChecker(CFG, [item.box])
    assert checker.pose(a) is None and checker.pose(b) is None
    at, q, pair = checker.link(a, b)
    assert 0 < at < 1 and pair[1] == "Obiekt 1"
    assert np.allclose(q, a + at * (b - a))
    planner = Planner(CFG, [item], margin=0)
    assert not planner.edge(a, b)
    assert planner.conflict.pair[1] == "Obiekt 1" and 0 < planner.conflict.time < planner.duration(a, b)


def test_thin_wall_agrees_with_pybullet():
    p = pytest.importorskip("pybullet")
    from scipy.spatial.transform import Rotation

    item, a, b = wall()
    client = p.connect(p.DIRECT)
    try:

        def body(box):
            shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[float(v) for v in box[2]])
            return p.createMultiBody(0, shape)

        def place(index, box):
            p.resetBasePositionAndOrientation(
                index, [float(v) for v in box[0]], Rotation.from_matrix(box[1]).as_quat().tolist()
            )

        parts = assembly(a, CFG)[0]
        fence = body(item.box)
        place(fence, item.box)
        jaws = {name: body(parts.bounds[name]) for name in JAWS}
        # Gęsty przebieg niezależnym silnikiem: 0,05° na krok.
        touched = []
        for t in np.linspace(0, 1, 401):
            bounds = assembly(a + t * (b - a), CFG)[0].bounds
            for name, index in jaws.items():
                place(index, bounds[name])
            p.performCollisionDetection()
            if any(
                contact[8] < -0.01
                for i in jaws.values()
                for contact in p.getClosestPoints(i, fence, 0.0)
            ):
                touched.append(t)
    finally:
        p.disconnect(client)
    assert touched and touched[0] > 0 and touched[-1] < 1
    at, _, _ = CollisionChecker(CFG, [item.box]).link(a, b)
    assert touched[0] - 0.01 <= at <= touched[-1] + 0.01


def test_free_link_has_no_mesh_contact():
    """Odcinki uznane za wolne sprawdzamy gęsto na siatkach."""
    rng = np.random.default_rng(8)
    box = np.array([170.0, 30, 60]), np.eye(3), np.array([4.0, 60, 60])
    checker = CollisionChecker(CFG, [box], tooling=False)
    free = blocked = 0
    while free < 12 or blocked < 2:
        a = Planner(CFG).ik([rng.uniform(150, 220), rng.uniform(-90, 90), rng.uniform(40, 90)])
        b = np.clip(a + rng.uniform(-9, 9, 6) * [1, 1, 1, 1, 1, 0], *LIMITS)
        if checker.pose(a) or checker.pose(b):
            continue
        if checker.link(a, b):
            blocked += 1
            continue
        free += 1
        for t in np.linspace(0, 1, 25):
            parts = assembly(a + t * (b - a), CFG)[0]
            shrunk = box[0], box[1], box[2] - FINE_MM / 2
            assert not box_contacts(parts, shrunk) and not Scene(parts).contacts()


def test_load_follows_tool():
    q = Planner(CFG).ik([200, 0, 60], width=25)
    parts, tip, _ = assembly(q, CFG)
    box = cargo(q, CFG, 25).box
    load = Load.grasp(box, parts, tip)
    turned = np.array(q) + [10, 0, 0, 0, 35, 0]
    moved, frame, _ = assembly(turned, CFG)[:2] + (None,)
    center, axes, half = load.at(moved, frame)
    assert np.allclose(axes.T @ axes, np.eye(3)) and np.allclose(half, box[2])
    # Pionowy klocek obraca się o różnicę kątów podstawy i nadgarstka.
    cos = np.clip(abs(axes[:, 0] @ box[1][:, 0]), 0, 1)
    assert np.degrees(np.arccos(cos)) == pytest.approx(25, abs=0.01)
    assert np.linalg.norm(center - frame) == pytest.approx(np.linalg.norm(box[0] - tip))
    tilted = np.array(q) + [0, 0, 0, 20, 0, 0]
    axes = load.at(*assembly(tilted, CFG)[:2])[1]
    assert abs(axes[2, 2]) == pytest.approx(np.cos(np.radians(20)), abs=1e-6)


def test_turned_load_hits_post():
    """Końce klocka sięgają dalej niż szczęki, więc kolizję daje dopiero obrót z klockiem."""
    planner = Planner(CFG)
    q = planner.ik([200, 0, 40], width=25)
    parts, tip, _ = assembly(q, CFG)
    load = Load.grasp(cargo(q, CFG, 25).box, parts, tip)
    end = np.array(q) + [0, 0, 0, 0, 60, 0]
    found = []
    for angle in range(0, 360, 10):
        x, y = 200 + 36 * np.cos(np.radians(angle)), 36 * np.sin(np.radians(angle))
        checker = CollisionChecker(CFG, [(np.array([x, y, 41.0]), np.eye(3), np.array([2.0, 2, 2]))])
        if any(checker.pose(p, item) for p in (q, end) for item in (None, load)) or checker.link(q, end):
            continue
        if hit := checker.link(q, end, load):
            found.append(hit[2])
    assert found and set(found) == {("klocek", "Obiekt 1")}


def test_brick_may_not_touch_table():
    q = Planner(CFG).ik([240, 0, 2], width=25)
    parts, tip, _ = assembly(q, CFG)
    load = Load.grasp(cargo(q, CFG, 25).box, parts, tip)
    checker = CollisionChecker(CFG)
    assert checker.pose(q, load) is None
    lower = Planner(CFG).ik([240, 0, 1.5], width=25)
    assert checker.pose(lower, load) == ("klocek", "stol")


def test_retreat_reverses_descent():
    planner = Planner(CFG)
    a, b = [230, -85, 2], [230, 85, 2]
    rows = np.array(planner.pick(a, b))
    drop, retreat = rows[-14:-7], rows[-7:]
    assert np.allclose(retreat[:, :5], drop[::-1, :5])
    assert (retreat[:, 5] != drop[:, 5]).all()
    plan = schedule(planner, rows, 25)
    # Szczęki otwarte o 6 mm na stronę, okładziny wystają po 2 mm.
    assert plan.release == pytest.approx(4, abs=0.05)


def test_retreat_into_brick_is_rejected():
    planner = Planner(CFG)
    q = planner.ik([240, 0, 2], width=37)
    box = cargo(q, CFG, 25).box
    planner.switch(Load.rest(box))
    rows = [planner.ik(p, 37) for p in curve([240, 0, 2], [240, 0, 44], count=6)]
    assert planner.follow(rows) == rows
    # Klocek 40 mm nie mieści się między szczękami otwartymi na 37 mm.
    planner.switch(Load.rest((box[0], box[1], np.array([37.5, 20, 7.5]))))
    with pytest.raises(CollisionError, match="szczeka"):
        planner.follow(rows)


def test_first_conflict_on_path():
    post = Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0)
    planner = Planner(CFG, [post])
    with pytest.raises(CollisionError) as caught:
        planner.path(curve([235, -85, 2], [235, 85, 2]))
    error = caught.value
    hit = error.conflict
    assert hit.pair[1] == "Obiekt 1" and hit.time > 0
    assert hit.index == len(error.samples) - 1 and error.objects == [post]
    times = [t for _, t, _ in error.samples]
    assert times == sorted(times) and times[-1] == pytest.approx(hit.time)
    assert np.allclose(error.samples[-1][0], hit.q)
    checker = planner.checker
    assert all(checker.pose(q) is None for q, _, _ in error.samples[:-1:4])
    assert checker.pose(hit.q) == hit.pair
    json.dumps(hit.report(), allow_nan=False)


def test_schedule_reports_conflict():
    planner = Planner(CFG)
    a, b = planner.ik([235, -85, 20]), planner.ik([235, 85, 20])
    post = Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0)
    with pytest.raises(CollisionError) as caught:
        schedule(Planner(CFG, [post]), [a, b])
    error = caught.value
    assert error.conflict.index == len(error.samples) - 1 > 5
    times = [t for _, t, _ in error.samples]
    assert times == sorted(times) and 0 < times[-1] == pytest.approx(error.conflict.time)


def test_track_times_conflict():
    item, a, b = wall()
    track = Track(CollisionChecker(CFG, [item.box]))
    assert track.feed(a, 0) is None
    hit = track.feed(b, 2.0)
    assert 0 < hit.time < 2 and hit.index == 1 and track.conflict is hit
    assert track.samples[-1][1] == pytest.approx(hit.time)


def test_pose_rules():
    checker = CollisionChecker(CFG)
    assert checker.pose([200, 90, 90, 90, 90, 90]) == ("oś 1", "limit")
    assert checker.pose([90]) == ("pozycja", "liczba osi")
    q = [90, 15, 120, 90, 90, 90]
    assert checker.pose(q) == contacts(assembly(q, CFG)[0])[0]
    with pytest.raises(InterruptedError):
        CollisionChecker(CFG, cancelled=lambda: True).pose(CFG.rest_angles)
    with pytest.raises(ValueError):
        CollisionChecker(CFG, slack=-1)


def test_checker_is_freed_at_once():
    """Kontroler z siatkami STL znika razem z ostatnim odwołaniem, bez czekania na gc."""
    import gc
    from weakref import ref


    cfg = load_config()
    gc.disable()
    try:
        plan = Planner(cfg, [], margin=0, tooling=True)
        assert plan.edge(cfg.rest_angles, cfg.rest_angles)
        dead = ref(plan), ref(plan.checker)
        del plan
        assert dead[0]() is None and dead[1]() is None
    finally:
        gc.enable()

"""Rozwiązania IK, przyczyny braku rozwiązania, zapas kątowy i osobliwości."""

import math

import numpy as np
import pytest

from host.config import load_config
from host.config.fitting import equip
from host.config.tools import ADAPTIVE, JENGA
from host.ik.analysis import (
    STOP_MM,
    WARN_MM,
    Cause,
    NoSolution,
    closest,
    explain,
    jacobian,
    limits,
    margins,
    mobility,
    solutions,
)
from host.simulation.scene import geometry
from host.simulation.target import target_plan

CFG = load_config()


def goals(n, seed=0):
    rng = np.random.default_rng(seed)
    for _ in range(n):
        xyz = rng.uniform([0, -300, 0], [400, 300, 400])
        yield list(map(float, xyz)), float(rng.uniform(-90, 90)), float(rng.uniform(0, 180))


@pytest.mark.parametrize("tool", [JENGA, ADAPTIVE], ids=["jenga", "adaptacyjny"])
def test_every_solution_reaches_goal_and_matches_solver(tool):
    cfg = equip(CFG, tool)
    solved = 0
    for xyz, pitch, roll in goals(400):
        found = solutions(xyz, pitch=pitch, roll=roll, cfg=cfg)
        for s in found:
            if s.q:
                assert geometry(list(s.q), cfg)[0][-1] == pytest.approx(xyz, abs=1e-6)
                assert s.problems == limits(s.q, cfg)
        try:
            q = target_plan(cfg, [90, 90, 90, 90, roll, 90], xyz, pitch)[-1][1:]
        except ValueError:
            continue
        solved += 1
        same = [s for s in found if s.ok and np.allclose(s.q, q, atol=1e-6)]
        assert len(same) == 1 and same[0].elbow == "góra"
    assert solved > 80


@pytest.mark.parametrize("tool", [JENGA, ADAPTIVE], ids=["jenga", "adaptacyjny"])
def test_jacobian_matches_differences(tool):
    cfg = equip(CFG, tool)
    for q in ([70, 80, 100, 60, 20, 90], [120, 40, 60, 120, 150, 90]):
        j = jacobian(q, cfg)
        for i, wrist in enumerate((0, -1, 1)):
            ends = []
            for step in (-1e-4, 1e-4):
                moved = np.array(q, float)
                moved[i] += step
                moved[3] += wrist * step  # stałe pochylenie narzędzia
                ends.append(geometry(list(moved), cfg)[0][-1])
            assert (ends[1] - ends[0]) / 2e-4 == pytest.approx(j[:, i], abs=1e-4)


def test_singular_poses_are_reported():
    good = mobility([90, 75, 90, 60, 90, 90], CFG)
    assert good.state == "dobrze" and good.worst > WARN_MM and not good.reason
    straight = mobility([90, 60, 0, 90, 90, 90], CFG)
    assert straight.state == "osobliwość" and "łokieć" in straight.reason
    assert straight.worst == pytest.approx(0, abs=1e-9) and STOP_MM > 0
    # Przy wyprostowanym ramieniu nie da się ruszyć wzdłuż ogniw.
    a = math.radians(60)
    assert abs(straight.directions[2] @ [math.cos(a), 0, math.sin(a)]) == pytest.approx(1)
    q = [s for s in solutions((4, 0, 330), pitch=0, roll=90, cfg=CFG) if s.q][0].q
    near = mobility(q, CFG)
    assert near.state != "dobrze" and "osi podstawy" in near.reason


def test_margin_is_normalized():
    middle = [(j.min_deg + j.max_deg) / 2 for j in CFG.joints]
    assert margins(middle, CFG) == pytest.approx(1)
    q = middle.copy()
    q[1], q[2] = CFG.joints[1].max_deg, CFG.joints[2].min_deg - 13.5
    assert margins(q, CFG)[1:3] == pytest.approx([0, -0.2])


@pytest.mark.parametrize(
    "xyz, pitch, cause, text",
    [
        ((600, 0, 100), -90, Cause.FAR, "poza zasięgiem"),
        ((178.85, 0, 116.15), 0, Cause.NEAR, "za blisko barku"),
        ((40, 0, 5), -90, Cause.LIMIT, "przekracza limit"),
        ((math.nan, 0, 5), -90, Cause.DATA, "Niepoprawne"),
    ],
)
def test_causes(xyz, pitch, cause, text):
    error = explain(xyz, pitch=pitch, roll=90, cfg=CFG)
    assert isinstance(error, NoSolution) and error.cause is cause and text in str(error)


def test_tool_offset_near_base_and_planner_message():
    cfg = equip(CFG, ADAPTIVE)
    found = closest(solutions((5, 0, 100), pitch=-90, roll=0, cfg=cfg))
    assert found.problems[0].cause is Cause.BASE
    with pytest.raises(NoSolution, match="mm poza zasięgiem"):
        target_plan(CFG, CFG.rest_angles, [600, 0, 50], -90)
    assert explain((150, 0, 40), pitch=-90, roll=90, cfg=CFG) is None

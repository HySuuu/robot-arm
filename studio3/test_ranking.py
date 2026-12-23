"""Ranking IK, dobór orientacji, skoki na trasie, mapa limitu i okno rozwiązań."""

from dataclasses import replace
import math

import numpy as np
import pytest

from host.config import load_config
from host.config.fitting import equip
from host.config.tools import ADAPTIVE
from host.ik.analysis import Cause, NoSolution

from .balance import Settings, analyze, capacity, levels
from .checker import CollisionChecker
from .planner import Planner, curve
from .ranking import Choice, Ranking, Weights, jumps, orient, rank

CFG = load_config()
GOAL = [200.0, 40.0, 60.0]


def ranking(boxes=(), cfg=CFG, **options):
    return Ranking(CollisionChecker(cfg, boxes), cfg.rest_angles, **options)


def test_larger_clearance_wins():
    only = Weights(1, 0, 0, 0)
    wall = np.array([265.0, 55, 100]), np.eye(3), np.array([5.0, 60, 100])
    found = rank(ranking([wall], weights=only), GOAL, pitch=-75, roll=90, pitch_tolerance=15)
    gaps = [c.clearance for c in found]
    assert gaps == sorted(gaps, reverse=True) and gaps[0] > gaps[-1] + 2
    free = rank(ranking(weights=only), GOAL, pitch=-75, roll=90, pitch_tolerance=15)
    assert free[0].clearance >= gaps[0]


def test_margin_and_tool_are_used():
    only = Weights(0, 1, 0, 0)
    found = rank(ranking(weights=only), GOAL, pitch=-70, roll=90, pitch_tolerance=20)
    assert min(found[0].margins) == max(min(c.margins) for c in found)
    assert found[0].tightest == int(np.argmin(found[0].margins)) + 1
    other = rank(ranking(cfg=equip(CFG, ADAPTIVE), weights=only), GOAL, pitch=-70, roll=90)
    assert not np.allclose(other[0].q, rank(ranking(weights=only), GOAL, pitch=-70, roll=90)[0].q)
    with pytest.raises(ValueError):
        Weights(0, 0, 0, 0)


def test_roll_may_flip_by_half_turn():
    found = rank(ranking(), GOAL, pitch=-80, roll=5)
    assert {c.roll for c in found} == {5}
    found = rank(ranking(), GOAL, pitch=-80, roll=0)
    assert {c.roll for c in found} == {0, 180}


def test_orientation_is_optimal_and_in_tolerance():
    optimize = pytest.importorskip("scipy.optimize")
    r = ranking()
    best = orient(r, GOAL, pitch=-70, roll=80, pitch_tolerance=12, roll_tolerance=10)
    assert abs(best.pitch + 70) <= 12 and abs(best.roll - 80) <= 10
    assert best.cost <= rank(r, GOAL, pitch=-70, roll=80, pitch_tolerance=12, roll_tolerance=10)[0].cost

    def cost(x):
        good, _ = r.at(GOAL, float(x[0]), float(x[1]))
        return min((c.cost for c in good if isinstance(c, Choice)), default=10.0)

    reference = min(
        optimize.minimize(cost, start, method="Nelder-Mead", bounds=[(-82, -58), (70, 90)]).fun
        for start in ((-70, 80), (-80, 72), (-60, 88))
    )
    assert best.cost == pytest.approx(reference, abs=0.01)


def test_rejection_reasons():
    with pytest.raises(NoSolution) as far:
        rank(ranking(), [500, 0, 0], pitch=-80, roll=90, pitch_tolerance=10)
    assert far.value.cause is Cause.FAR
    block = np.array([200.0, 40, 60]), np.eye(3), np.array([40.0, 40, 40])
    with pytest.raises(NoSolution, match="Obiekt 1") as hit:
        rank(ranking([block]), GOAL, pitch=-80, roll=90, pitch_tolerance=10)
    assert hit.value.cause is Cause.COLLISION
    with pytest.raises(NoSolution) as limit:
        rank(ranking(), [40, 0, 5], pitch=-90, roll=90)
    assert limit.value.cause is Cause.LIMIT


def test_continuity():
    planner = Planner(CFG)
    rows = [planner.ik(p) for p in curve([160, -90, 60], [160, 90, 60])]
    assert not jumps(rows, CFG)
    # Prosta przez oś podstawy wymaga natychmiastowego obrotu o 180°.
    points = [[0.5, y, 540] for y in (-30, -10, 10, 30)]
    from host.ik.analysis import solutions

    rows = [[s for s in solutions(p, pitch=90, roll=90, cfg=CFG) if s.ok][0].q for p in points]
    found = jumps(rows, CFG)
    assert [j.index for j in found] == [2] and found[0].axis == 1 and found[0].degrees > 160


def test_path_refuses_jump(monkeypatch):
    planner = Planner(CFG)
    rows = iter([[20, 80, 100, 60, 90, 90], [160, 80, 100, 60, 90, 90]])
    monkeypatch.setattr(planner, "ik", lambda *a: np.array(next(rows), float))
    with pytest.raises(ValueError, match="Skok IK na odcinku 1"):
        planner.path([[1, 0, 0], [2, 0, 0]])


def test_model_capacity():
    row = analyze(CFG, CFG.rest_angles, Settings())
    limit = capacity(row)
    assert analyze(CFG, CFG.rest_angles, replace(Settings(), payload=limit - 0.1))["state"] == "w zakresie"
    assert capacity(dict(state="IK")) == 0 and capacity(dict(interval_g=[5, 40])) == 0
    assert capacity(dict(interval_g=[0, None])) == math.inf
    assert levels([dict(interval_g=[0, v]) for v in (100, 200, 300)])["median"] == 200
    assert levels([dict(state="kolizja")]) is None


def test_window(window, app):
    pytest.importorskip("PySide6.QtWidgets")
    from .ik_ui import Solutions

    d = Solutions(window)
    for field, v in zip(d.xyz, GOAL):
        field.setValue(v)
    d.launch()
    d.worker.wait()
    app.processEvents()
    assert d.table.rowCount() == len(d.choices) > 3, d.text.text()
    assert "Osie" in d.text.text() and d.selected == d.choices[0]
    d.use()
    assert window.q == list(d.choices[0].q)
    d.xyz[0].setValue(600)
    d.launch()
    d.worker.wait()
    app.processEvents()
    assert "poza zasięgiem" in d.text.text() and not d.show_pose.isEnabled()
    d.done(0)
    d.deleteLater()


def test_load_map_colors(window):
    pytest.importorskip("PySide6.QtWidgets")
    from .balance_ui import Balance

    d = Balance(window)
    row = dict(x=100, y=0, **analyze(CFG, CFG.rest_angles, Settings()))
    d.rows = [row, dict(x=0, y=0, state="IK", reason="Cel 30 mm poza zasięgiem")]
    d.view.setCurrentIndex(1)
    assert "nie udźwig" in d.status.text()
    assert "30 mm" in d.table.item(14, 14).toolTip()
    first = d.table.item(10, 14).background().color().name()
    d.view.setCurrentIndex(0)
    assert d.table.item(10, 14).background().color().name() != first
    d.done(0)
    d.deleteLater()


def test_directions_in_3d():
    pytest.importorskip("moderngl")
    from .renderer import Renderer

    flags = dict(wires=False, equipment=False, zones=True, cloud=False)
    r = Renderer()
    try:
        r.scene(CFG.rest_angles, CFG, flags, [])
        before = r.draw(400, 300)
        r.axes = True
        r.scene(CFG.rest_angles, CFG, flags, [])
        assert r.gauge == 6 and r.mobility.state == "dobrze"
        assert r.draw(400, 300) != before
        r.scene([90, 60, 0, 90, 90, 90], CFG, flags, [])
        assert r.mobility.state == "osobliwość"
    finally:
        r.close()

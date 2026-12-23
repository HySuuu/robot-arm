from dataclasses import replace
import itertools
import json
from types import SimpleNamespace

import numpy as np
import pytest

from host.config import load_config
from host.simulation.workbench import SHAPES, Obstacle
from tools import route_benchmark

from .checker import CollisionError
from .planner import Planner
from .routing import CHOICES, Candidate, clearance, length, pareto, pick, read_cases, search, shortcut

CFG = load_config()
A, B = (155, -85, 20), (155, 85, 20)
POST = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 80, 0)


@pytest.fixture(scope="module")
def found():
    return search(CFG, A, B, [POST], attempts=2, seconds=600)


def test_routes_are_valid_and_repeatable(found):
    assert not found.timeout and found.attempts == 2 and not found.failures
    assert {c.seed for c in found.candidates} == {42, 43}
    p = Planner(CFG, [POST])
    for c in found.candidates:
        rows = c.trajectory.rows
        # Bez wspólnej pamięci planera: ta sama trasa musi być wolna także w nowym.
        assert all(p.edge(a, b) for a, b in zip(rows, rows[1:]))
        assert c.trajectory.xyz[0] == pytest.approx(A, abs=1e-6) and c.trajectory.xyz[-1] == pytest.approx(B, abs=1e-6)
        assert c.clearance == pytest.approx(clearance(p, c.trajectory, [POST.box])) and c.clearance >= 5 - 0.5
    first, second = (next(c.trajectory for c in found.candidates if c.seed == s) for s in (42, 43))
    assert len(first.rows) != len(second.rows) or np.abs(np.subtract(first.rows, second.rows)).max() > 1
    again = search(CFG, A, B, [POST], attempts=1, seconds=600)
    assert again.candidates[0].trajectory.rows == first.rows and again.best in again.candidates


def test_first_route_matches_previous_planner(found):
    p = Planner(CFG, [POST])
    rows = p.route(p.ik(A), p.ik(B))
    assert np.allclose(rows, found.candidates[0].trajectory.rows)


def test_shortcut_removes_detour():
    p = Planner(CFG)
    a, b = p.ik(A), p.ik(B)
    rows = [a, a + [10, 20, 0, 0, 0, 0], (a + b) / 2 + [0, 25, -10, 0, 0, 0], b]
    results = [shortcut(p, rows, np.random.default_rng(3)) for _ in range(2)]
    assert np.array_equal(*results) and length(p, results[0]) == pytest.approx(length(p, [a, b]))
    assert np.array_equal(results[0][0], a) and np.array_equal(results[0][-1], b)


def test_shortcut_keeps_obstacle_margin():
    p = Planner(CFG, [POST])
    high = p.ik((155, 0, 120))
    rows = [p.ik(A), p.ik((155, -85, 120)), high, p.ik((155, 85, 120)), p.ik(B)]
    assert all(p.edge(a, b) for a, b in zip(rows, rows[1:]))
    short = shortcut(p, rows, np.random.default_rng(0), 8)
    assert length(p, short) < length(p, rows) and not p.edge(rows[0], rows[-1])
    assert all(Planner(CFG, [POST]).edge(a, b) for a, b in zip(short, short[1:]))


def test_pareto_and_choice():
    assert pareto([[1, 3], [2, 2], [3, 1], [3, 3], [2, 2]]) == [True, True, True, False, True]
    quick, light, wide = (
        Candidate(SimpleNamespace(duration=t, peak=m), 0, False, 1.0, gap)
        for t, m, gap in ((1, 9, 5), (2, 3, 8), (4, 8, 30))
    )
    options = [quick, light, wide]
    assert [pick(options, key) for key in ("czas", "moment", "odstęp")] == [quick, light, wide]
    assert pick(options, "kompromis", 0) is quick and pick(options, "kompromis", 5) is light
    assert set(CHOICES) == {"kompromis", "czas", "moment", "odstęp"}
    with pytest.raises(ValueError):
        pick(options, "inny")


def test_timeout_keeps_finished_route(found, monkeypatch):
    # Zegar staje się późny dopiero po zapisaniu pierwszej trasy.
    from . import routing

    now = [0.0]
    original = routing.shortcut

    def late(*args, **kwargs):
        now[0] = 100.0
        return original(*args, **kwargs)

    monkeypatch.setattr(routing, "shortcut", late)
    partial = search(CFG, A, B, [POST], attempts=2, seconds=50, clock=lambda: now[0])
    assert partial.timeout and len(partial.candidates) == 1 and partial.failures == 0
    assert partial.best.trajectory.rows == found.candidates[0].trajectory.rows


def test_timeout_without_route_and_cancel():
    ticks = itertools.count()
    with pytest.raises(ValueError, match="Nie znaleziono trasy w 5 s"):
        search(CFG, A, B, [POST], seconds=5, clock=lambda: next(ticks))
    with pytest.raises(InterruptedError):
        search(CFG, A, B, [POST], cancelled=lambda: True)


def test_direct_route_and_errors():
    free = search(CFG, A, B, attempts=5)
    assert free.attempts == 1 and len(free.candidates) == 1 and free.best.front
    with pytest.raises(CollisionError, match="na końcu odcinka"):
        search(CFG, A, B, [replace(POST, y=-85)])
    for wrong in (dict(attempts=0), dict(seconds=0), dict(seconds=float("nan")), dict(choice="inny")):
        with pytest.raises(ValueError):
            search(CFG, A, B, **wrong)


def test_scenes(tmp_path):
    cases = read_cases(route_benchmark.SCENES)
    assert len(cases) == 8 and any(not c.objects for c in cases)
    for case in cases:
        # Oba końce muszą być wolne, a poza pierwszą sceną prosta droga zablokowana.
        p = Planner(CFG, case.objects, case.margin, tooling=True, slack=5)
        a, b = p.ik(case.start), p.ik(case.goal)
        p.ends(a, b)
        assert p.edge(a, b) == (not case.objects)
    data = json.loads(route_benchmark.SCENES.read_text(encoding="utf-8"))
    for change in (dict(version=2), dict(cases=[{"name": "x"}]), dict(cases=data["cases"][:1] * 2)):
        path = tmp_path / "zła.json"
        path.write_text(json.dumps({**data, **change}), encoding="utf-8")
        with pytest.raises(ValueError):
            read_cases(path)


def test_benchmark(tmp_path):
    data = json.loads(route_benchmark.SCENES.read_text(encoding="utf-8"))
    blocked = {**data["cases"][1], "name": "Zajęty cel"}
    blocked["objects"] = [{**blocked["objects"][0], "y": 85}]
    scenes = tmp_path / "sceny.json"
    scenes.write_text(json.dumps({"version": 1, "cases": [data["cases"][0], blocked]}), encoding="utf-8")
    rows = route_benchmark.report(tmp_path, scenes, seeds=2)
    assert [r["znaleziono"] for r in rows] == [1, 1, 0, 0] and "Kolizja" in rows[2]["powod"]
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert "| Droga wolna | 2/2" in text and "| Zajęty cel | 0/2" in text
    assert route_benchmark.wilson(5, 10) == pytest.approx([0.2366, 0.7634], abs=1e-4)
    with pytest.raises(ValueError):
        list(route_benchmark.run(CFG, [], seeds=0))


def test_window(found):
    from PySide6.QtWidgets import QApplication, QWidget

    from .motion import KINDS, Compute, Setup, comparison

    options = dict(kind="rrt", start=list(A), end=list(B), margin=5, weight=0.5, attempts=2, seconds=30)
    job = Compute(CFG, options, [])
    job.run()
    assert not job.error and job.found.best.trajectory is job.result.data
    text = comparison(found)
    assert text.count("ziarno") == len(found.candidates) and text.count("▶") == 1 and comparison(None) == ""
    assert "przerwał" in comparison(replace(found, timeout=True))
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.objects, window.cad, window.cfg = [], SimpleNamespace(active=False), CFG
    dialog = Setup(window, list(KINDS.values()).index("rrt"))
    assert dialog.choice.isEnabled() and all(dialog.fields[k][0].isEnabled() for k in ("attempts", "seconds", "seed"))
    dialog.mode.setCurrentIndex(0)
    assert not dialog.choice.isEnabled() and not dialog.fields["seed"][0].isEnabled()
    dialog.deleteLater()
    app.processEvents()

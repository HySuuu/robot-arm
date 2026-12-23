import math
from types import SimpleNamespace

import numpy as np
import pytest

from host.config import load_config
from host.simulation.workbench import SHAPES, Obstacle

from .checker import CollisionError
from .laws import BUILD, LAWS, Quintic, SCurve, joint_law
from .paths import FINEST, Arc, Timeline, deviation, move, polyline, tips, trace
from .planner import Planner, smooth
from .trajectory import limits

CFG = load_config()
A, B = (155.0, -85.0, 40.0), (155.0, 85.0, 40.0)
LIFT = (A, (155.0, -85.0, 90.0), (155.0, 85.0, 90.0), B)


def rates(profile, n=20001):
    t = np.linspace(0, profile.duration, n)
    values = profile(t)
    result = []
    for _ in range(3):
        values = np.diff(values) / (t[1] - t[0])
        result.append(values)
    return profile(t), result


# Pełny profil, bez stałego przyspieszenia, bez jazdy ze stałą prędkością i bardzo krótka droga.
@pytest.mark.parametrize("case", [(100, 50, 100, 400), (100, 20, 200, 400), (10, 50, 100, 1000), (0.01, 50, 100, 400)])
def test_profiles_respect_limits(case):
    distance, *bounds = case
    for law in LAWS:
        profile = BUILD[law](distance, *bounds)
        values, found = rates(profile, 4001)
        assert values[0] == 0 and values[-1] == pytest.approx(distance) and (np.diff(values) >= -1e-9).all()
        for order, (rate, bound) in enumerate(zip(found, bounds)):
            assert np.abs(rate).max() <= bound * 1.01 + (order == 2) * 1e-3
        # Co najmniej jeden limit wyznacza czas.
        assert max(np.abs(r).max() / b for r, b in zip(found, bounds)) > 0.98
    assert SCurve(*case).duration <= Quintic(*case).duration


def test_scurve_known_case():
    # Droga 100, v 50, a 100, j 400: narastanie 0,25 s, rozpędzanie 0,75 s, razem 2,75 s.
    profile = SCurve(100, 50, 100, 400)
    assert profile.duration == pytest.approx(2.75) and float(profile(1.375)) == pytest.approx(50)
    assert SCurve(0, 1, 1, 1).duration == 0 == Quintic(0, 1, 1, 1).duration
    # Sam limit szarpnięcia: cztery fazy po cbrt(d / 2j).
    assert SCurve(2, 1e6, 1e6, 1).duration == pytest.approx(4)
    for bad in ((-1, 1, 1, 1), (1, 0, 1, 1), (1, 1, math.nan, 1)):
        with pytest.raises(ValueError):
            SCurve(*bad)


def test_axes_finish_together():
    bounds = limits(CFG)
    delta = np.array([60, -30, 20, 0, 5, 0.0])
    for law in LAWS:
        profile, slowest = joint_law(delta, bounds, law)
        alone = [joint_law(np.eye(6)[i] * d, bounds, law)[0].duration for i, d in enumerate(delta)]
        assert profile.duration >= max(alone) - 1e-9 and slowest == int(np.argmax(alone))
        _, found = rates(profile, 4001)
        for rate, bound in zip(found, bounds):
            assert (np.abs(rate).max() * np.abs(delta) <= bound * 1.01).all()
    assert joint_law(np.zeros(6), bounds)[0].duration == 0
    with pytest.raises(ValueError):
        joint_law([math.nan] * 6, bounds)


def test_deviation_matches_hand_calculation():
    line = np.array([[0, 0, 0], [10, 0, 0.0]])
    assert deviation([[5, 3, 4], [-3, 0, 0], [13, 4, 0]], line).tolist() == pytest.approx([5, 3, 5])


@pytest.mark.parametrize("law", LAWS)
def test_line_and_arc_accuracy(law):
    p = Planner(CFG)
    arc = Arc(A, B, (185, 0, 42))
    for piece in (*polyline([A, B]), arc):
        m = move([piece], p.ik, CFG, law=law)
        assert m.usage.max() <= 1 + 1e-6 and m.path_error <= 0.5
        assert m.xyz[0] == pytest.approx(A, abs=1e-6) and m.xyz[-1] == pytest.approx(B, abs=1e-6)
        # Niezależny pomiar na gęstej siatce między próbkami.
        dense = np.concatenate([np.linspace(a, b, 9) for a, b in zip(m.q, m.q[1:])])
        assert deviation(tips(dense, CFG), trace(piece)).max() == pytest.approx(m.path_error, abs=0.02)
    radii = np.linalg.norm(m.xyz - arc.center, axis=1)
    assert radii == pytest.approx(arc.radius, abs=1e-6)
    assert deviation([[185, 0, 42]], trace(arc))[0] < 0.01
    with pytest.raises(ValueError):
        Arc(A, B, (155, 0, 40))


def test_tolerance_adds_samples():
    p = Planner(CFG)
    loose, tight = (move(polyline([A, B]), p.ik, CFG, tolerance=t) for t in (0.5, 0.05))
    assert tight.dt < loose.dt and tight.path_error <= 0.05 and tight.dt >= FINEST
    with pytest.raises(ValueError):
        move(polyline([A, B]), p.ik, CFG, tolerance=0)


@pytest.mark.parametrize("law", LAWS)
def test_corners_stay_in_tolerance(law):
    p = Planner(CFG)
    pieces = polyline(LIFT)
    stopped = move(pieces, p.ik, CFG, law=law)
    path = np.concatenate([trace(piece) for piece in pieces])
    assert stopped.corner_error == 0
    for corner in (0.5, 2, 5):
        m = move(pieces, p.ik, CFG, law=law, corner=corner)
        assert m.usage.max() <= 1 + 1e-6 and m.duration <= stopped.duration
        assert m.corner_error <= corner + 1e-6
        dense = tips(np.concatenate([np.linspace(a, b, 5) for a, b in zip(m.q, m.q[1:])]), CFG)
        assert deviation(dense, path).max() <= corner + m.path_error + 1e-6
    assert m.duration < stopped.duration - 0.1 and m.corner_error > 1
    # Zawrócenie w tym samym miejscu i punkt na prostej też są dozwolone.
    assert move(polyline([A, B, A]), p.ik, CFG, law=law, corner=5).xyz[-1] == pytest.approx(A, abs=1e-6)


def test_blend_uses_available_tolerance():
    pieces = polyline([(0, 0, 0), (100, 0, 0), (100, 100, 0)])
    timeline = Timeline(pieces, [SCurve(100, 50, 100, 400)] * 2, [1, 1])
    timeline.blend(3)
    assert timeline.error(0) == pytest.approx(3, abs=0.01) and 0 < timeline.overlaps[0] < 2.75 / 2


def test_wrong_data():
    p = Planner(CFG)
    for points in ([A], [A, A], [A, (math.nan, 0, 0)]):
        with pytest.raises(ValueError):
            polyline(points)
    for wrong in (dict(law="inny"), dict(corner=-1), dict(tolerance=math.nan)):
        with pytest.raises(ValueError):
            move(polyline([A, B]), p.ik, CFG, **wrong)


def test_smooth_plan_and_collision():
    found = smooth(Planner(CFG), polyline(LIFT), corner=5)
    assert found.duration == pytest.approx(sum(dt for _, _, dt in found.samples)) and len(found.rows) == 25
    assert found.quality["naroze_mm"] <= 5 and found.samples[-1][1] == found.rows[-1]
    for i, q, _ in found.samples:
        assert 0 <= i < 25 and len(q) == 6
    wall = Obstacle(SHAPES[0], 155, 0, 0, 24, 24, 160, 0)
    with pytest.raises(CollisionError) as error:
        smooth(Planner(CFG, [wall]), polyline(LIFT), corner=5)
    hit = error.value.conflict
    assert 0 < hit.time < found.duration and error.value.samples[-1][0] == list(hit.q)


def test_window(monkeypatch):
    from .motion import KINDS, Compute, Setup, quality

    options = dict(kind="corner", start=list(A), end=list(B), control=[200, 0, 120], margin=5, weight=0.5,
                   width=25, roll=90, law="s-curve", corner=5, tolerance=0.5)
    job = Compute(CFG, options, [])
    job.run()
    assert not job.error
    text = quality(job.result.data)
    assert "S-curve" in text and "bark" in text and quality(None) == ""
    assert len(job.result.data.quality["momenty"]) == 4
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.objects, window.cad = [], SimpleNamespace(active=False)
    window.cfg = CFG
    dialog = Setup(window, list(KINDS.values()).index("line"))
    assert dialog.law.currentData() == "" and dialog.law.count() == 3
    assert not dialog.fields["tolerance"][0].isEnabled()
    dialog.law.setCurrentIndex(1)
    assert dialog.fields["tolerance"][0].isEnabled() and not dialog.fields["corner"][0].isEnabled()
    dialog.mode.setCurrentIndex(list(KINDS.values()).index("corner"))
    assert dialog.law.currentData() == "s-curve" and dialog.fields["corner"][0].isEnabled()
    dialog.mode.setCurrentIndex(0)
    assert not dialog.law.isEnabled() and dialog.law.currentData() == ""
    dialog.deleteLater()
    app.processEvents()


def test_report(tmp_path):
    from tools import trajectory_report

    found = trajectory_report.report(tmp_path, draw_plots=False)
    assert len(found) == 10 and all(r.moments.max() < 30 for r in found)
    gaps = [r.gap for r in found if r.gap is not None]
    assert not gaps or max(gaps) < 1e-6
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert "bez pomiaru na robocie" in text and "Wspólny czas" in text
    assert (tmp_path / "trajektorie.csv").read_text(encoding="utf-8").startswith("trasa;profil;t_s;os1_deg")


def test_report_plots(tmp_path):
    pytest.importorskip("matplotlib")
    from tools import trajectory_report

    trajectory_report.report(tmp_path)
    assert (tmp_path / "profile.png").stat().st_size > 10000 and (tmp_path / "naroza.png").exists()

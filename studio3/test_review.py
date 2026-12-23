"""Suwak odrzuconej trasy w oknie Studio."""

import json

import pytest

pytest.importorskip("fcl")

from host.simulation.workbench import SHAPES, Obstacle

POST = Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0)


def rejected(window, kind="line"):
    from .motion import KINDS, Setup

    window.objects = [POST]
    dialog = Setup(window, list(KINDS.values()).index(kind))
    dialog.launch()
    dialog.job.wait()
    dialog.complete()
    return dialog


def test_failed_plan_opens_review(window, app, tmp_path, monkeypatch):
    from . import review as module

    before = list(window.q)
    assert not window.motion.show_hit.isEnabled()
    dialog = rejected(window)
    assert "Obiekt 1" in dialog.hint.text() and not dialog.collision.isHidden()
    dialog.collision.click()
    view = window.motion.review
    error = window.motion.collision
    assert view.slider.value() == view.slider.maximum() == len(error.samples) - 1
    assert window.q == pytest.approx(error.conflict.q)
    assert "Obiekt 1" in window.motion.label and window.motion.objects == [POST]
    view.slider.setValue(0)
    app.processEvents()
    assert window.q == pytest.approx(error.samples[0][0]) and window.motion.label == "Trasa odrzucona"
    view.jump.click()
    assert window.q == pytest.approx(error.conflict.q)
    path = tmp_path / "kolizja.json"
    monkeypatch.setattr(module.QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    view.save.click()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["kolizja"]["second"] == "Obiekt 1" and len(saved["trasa"]) == len(error.samples)
    assert saved["trasa"][-1][0] == pytest.approx(error.conflict.time, abs=1e-3)
    view.close()
    assert window.motion.review is None and window.q == before and window.motion.label == ""


def test_playback_keeps_conflict(window):
    from host.simulation.scene import geometry

    q = [90, 100, 100, 70, 90, 90]
    x, y, z = map(float, geometry(q, window.cfg)[0][-1])
    window.objects = [Obstacle(SHAPES[0], x, y, max(0, z - 20), 20, 20, 60, 0)]
    assert window.play(iter([(window.q, 1.0), (q, 1.0)])) == 0
    error = window.motion.collision
    assert error.conflict.time > 0 and error.samples[0][1] == 0
    window.motion.open_review()
    window.motion.clear()
    assert window.motion.review is None


def test_carried_brick_is_shown(window):
    from .checker import CollisionError
    from .planner import Planner

    # Przeszkoda stoi na drodze podnoszenia, nad klockiem.
    shelf = Obstacle(SHAPES[0], 150, 45, 30, 20, 20, 5, 0)
    planner = Planner(window.cfg, [shelf], margin=0)
    with pytest.raises(CollisionError) as caught:
        planner.pick([150, 0, 2], [150, 120, 2], roll=0)
    assert window.motion.collided(caught.value)
    window.motion.open_review()
    loads = [load for _, _, load in caught.value.samples]
    assert (window.motion.payload is not None) == (loads[-1] is not None)
    window.motion.review.close()
    assert window.motion.payload is None


def test_other_errors_do_not_open_review(window):
    assert not window.motion.collided(ValueError("limit"))
    assert not window.motion.show_hit.isEnabled()

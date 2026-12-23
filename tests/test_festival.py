from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from host.config import load_config
from host.motion.processing import ProcessResult
from host.simulation.assembly import overlap
from host.simulation.tower import Block, Lift, feeder, route, slot
from host.ui.festival import Festival
from host.vision.exhibit import Gate, classify, classify_open, detect, pinch_preview

CFG = load_config()
CORNERS = [[0, 0], [480, 0], [480, 600], [0, 600]]


def test_gate():
    gate = Gate()
    assert [gate.update("V", i / 10) for i in range(10)].count("V") == 1
    assert gate.update("", 1) == ""
    assert gate.update("V", 1.1) == ""
    assert gate.update("V", 2) == ""
    assert gate.update("V", 2.2) == ""


def test_gestures():
    p = np.zeros((21, 3))
    p[9, 1] = -0.2
    assert classify(p) == ""
    p[[8, 12], 1] = -0.3
    assert classify(p) == "V"
    p[[16, 20], 1] = -0.3
    assert classify_open([SimpleNamespace(x=x, y=y, z=z) for x, y, z in p])
    p[4] = p[8]
    assert classify(p) == "PINCETA"
    proc = ProcessResult([90] * 6, [90] * 6, 47.5, 1, "")
    closed = pinch_preview(proc, p, CFG)
    p[4, 0] = 0.3
    opened = pinch_preview(proc, p, CFG)
    assert closed.angles[-1] == 9 and opened.angles[-1] == 171
    assert proc.angles[-1] == 90
    p[[8, 12, 16, 20], 1] = 0
    assert classify(p) == "KCIUK"


@pytest.mark.parametrize("angle", [0, 35, 90, 145])
def test_perspective(angle):
    img = np.zeros((600, 480, 3), np.uint8)
    poly = cv2.boxPoints(((200, 420), (150, 50), -angle)).astype(np.int32)
    cv2.fillConvexPoly(img, poly, (210, 210, 210))
    cv2.circle(img, (75, 80), 40, (255, 255, 255), -1)
    corners = np.float32([[65, 35], [510, 50], [540, 640], [30, 590]])
    warped = cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32(CORNERS), corners), (580, 680))
    items, _ = detect(warped, corners)
    assert len(items) == 1
    b = items[0]
    assert (b.x, b.y) == pytest.approx((280, -60), abs=1)
    assert abs((b.yaw - angle + 90) % 180 - 90) < 2
    lift = Lift(CFG, b, slot(0))
    lift.frame(30)
    assert lift.success()


@pytest.mark.parametrize("corners", [[], CORNERS[::-1], [[1, 1]] * 4, [CORNERS[i] for i in [0, 2, 1, 3]]])
def test_bad_mat(corners):
    with pytest.raises(ValueError):
        detect(np.zeros((600, 480, 3), np.uint8), corners)


def test_tower():
    previous = None
    placed = []
    for i in range(9):
        t = slot(i)
        lift = Lift(CFG, feeder(), t, previous)
        if previous:
            assert lift.rows[0] == previous
        _, b = lift.frame(lift.duration)
        assert lift.success() and b.released and b.center[2] == pytest.approx(7.5 + 15 * (i // 3))
        assert not any(overlap(b.box, o.box) for o in placed)
        placed.append(t.obstacle())
        previous = lift.rows[-1]
    with pytest.raises(ValueError):
        slot(-1)
    with pytest.raises(ValueError):
        route(CFG, Block(350, 0, 0), slot(0))


def test_restore_scene_and_guard():
    p = Festival.__new__(Festival)
    p.app = app = Mock()
    p.timer = p.original = None
    p.panel = app.tabs.select.return_value = "festival"
    p.layers = Mock()
    p.layers.get.return_value = 3
    p.tempo = Mock()
    p.tempo.get.return_value = 1
    p.pause_btn, p.progress = Mock(), Mock()
    p.choices = [Mock() for _ in range(3)]
    p.loop = Mock()
    p.loop.get.return_value = False
    p.info = Mock()
    p.info.get.return_value = "Klocek 1"
    app.cfg = CFG
    app.has_warning = False
    app.values = [Mock() for _ in range(6)]
    original = app.objects = [slot(1).obstacle()]
    p.demo()
    assert p.original is None
    app.live.session = None
    p.demo()
    assert app.objects == [] and app.prop is not None
    p.stop()
    assert app.objects is original and app.prop is None
    app.root.after_cancel.assert_called_once()
    p.play()
    assert p.waiting and not p.order and p.timer is None
    p.choose(1)
    assert p.target == 1 and not p.waiting
    p.pause()
    assert p.paused and p.timer is None
    p.pause()
    assert not p.paused and p.timer is not None
    p.elapsed = p.lift.duration
    p.tick()
    assert p.order == [1] and p.waiting
    p.choose(1)
    assert p.waiting
    p.choose(2)
    assert not p.waiting and p.target == 2
    p.stop()
    assert not p.waiting and p.original is None and app.objects is original

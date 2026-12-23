from dataclasses import replace

import cv2
import numpy as np
import pytest

from host.config import load_config
from host.simulation.tower import Block, slot

from .evidence import Evidence, plane, reproject
from .scattered import plan_scattered
from .watch import FIELD

CAM = (142.5, 0, 800)
MAT = np.zeros((600, 480, 3), np.uint8)
A = Block(180, -95, 40).obstacle()
B = Block(255, -75, 25).obstacle()
GOAL = slot(1).obstacle()


def observer():
    return Evidence([(1, A), (2, B)], 1, (GOAL.x, GOAL.y), GOAL.yaw, 15, CAM, MAT)


def test_perspective():
    corners = np.float32([[113, 82], [520, 91], [681, 533], [76, 573]])
    cam = np.float32(CAM[:2])
    matrix = cv2.getPerspectiveTransform(FIELD, corners)
    projected = cam + (FIELD - cam) * 800 / 785
    expected = cv2.perspectiveTransform(projected[None], matrix)[0]
    assert np.allclose(plane(corners, CAM), expected)
    assert plane(corners, None) is corners
    target = replace(GOAL, x=CAM[0] + (GOAL.x - CAM[0]) * 785 / 755, y=GOAL.y * 785 / 755)
    assert reproject(target, CAM, 45).x == pytest.approx(GOAL.x)
    with pytest.raises(ValueError):
        plane(corners, (0, 0, 15))


@pytest.mark.parametrize(
    "height,top,scale",
    [(800, 15, 1), (800, 45, 755 / 785), (800, 0, 800 / 785), (15.5, 15, 1), (46, 45, 1 / 31)],
)
def test_reprojection_height(height, top, scale):
    item = replace(GOAL, x=100.0, y=40.0)
    out = reproject(item, (0, 0, height), top)
    assert (out.x, out.y) == pytest.approx((100 * scale, 40 * scale))
    assert replace(out, x=item.x, y=item.y) == item


@pytest.mark.parametrize(
    "camera,top",
    [
        ((0, 0, 15), 15),
        ((0, 0, 15), 0),
        ((0, 0, 14), 0),
        ((0, 0, 0), 15),
        ((0, 0, -800), 15),
        ((0, 0, 45), 45),
        ((0, 0, 30), 45),
        ((0, 0, 800), -1),
        ((0, 0, float("nan")), 15),
        ((0, 0, float("inf")), 15),
        ((float("nan"), 0, 800), 15),
        ((0, 0, 800), float("nan")),
    ],
)
def test_reprojection_rejects_height(camera, top):
    with pytest.raises(ValueError, match="Kamera"):
        reproject(GOAL, camera, top)


def test_reprojection_without_camera():
    assert reproject(GOAL, None, 45) is GOAL


def test_evidence_rejects_camera_before_first_frame():
    with pytest.raises(ValueError, match="Kamera"):
        Evidence([(1, A), (2, B)], 1, (GOAL.x, GOAL.y), GOAL.yaw, 15, (0, 0, 15), MAT)


def test_ids_and_obstruction():
    e = observer()
    tracks = [(11, B), (19, GOAL)]
    assert e.update(tracks, MAT, 1) == "niepewny"
    e.update(tracks, MAT, 1)
    assert e.count == 1
    e.update(tracks, MAT, 1.1)
    hidden = MAT.copy()
    hidden[10:400, 50:150] = 200
    assert e.update(tracks, hidden, 1.2) == "zasłonięcie"
    for i in range(3):
        assert (e.update(tracks, MAT, 1.3 + i / 10) == "cel") == (i == 2)
    assert e.update(tracks, MAT, 4) == "niepewny"


@pytest.mark.parametrize(
    "items,result",
    [
        ([A, B], "źródło"),
        ([GOAL], "niepewny"),
        ([replace(GOAL, yaw=GOAL.yaw + 20), B], "obrót"),
        ([GOAL, replace(B, x=B.x + 12)], "niepewny"),
        ([B], "niepewny"),
        ([A, GOAL, B], "niepewny"),
    ],
)
def test_scene(items, result):
    e = observer()
    for i in range(3):
        e.update(list(enumerate(items)), MAT, i / 10)
    assert e.state == result


def test_recovery():
    a = Block(240, -145, 80).obstacle()
    b = Block(245, -30, 90).obstacle()
    _, r = plan_scattered(load_config(), [(1, a), (2, b)], defer=1)
    assert [s["id"] for s in r["steps"]] == [2, 1]
    assert r["deferred_id"] == 1

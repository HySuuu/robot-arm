from dataclasses import replace

import cv2
import numpy as np
import pytest

from host.vision.platform import MARKS

from .vision import identify
from .watch import Observer, board_demo, changed, locate, retry


@pytest.mark.parametrize("jenga", [False, True])
def test_board(jenga):
    img = board_demo(jenga)
    corners = locate(img)
    ref, _ = identify(img, corners, jenga, wide=True)
    warp = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [890, 0], [890, 1460], [0, 1460]]),
        np.float32([[70, 80], [875, 10], [844, 1455], [20, 1343]]),
    )
    photo = cv2.warpPerspective(img, warp, (900, 1500))
    for _ in range(4):
        found = locate(photo)
        items, _ = identify(photo, found, jenga, wide=True)
        assert len(items) == len(ref) == (2 if jenga else 3)
        assert sorted(o.x for o in items) == pytest.approx(sorted(o.x for o in ref), abs=1.5)
        assert sorted(o.y for o in items) == pytest.approx(sorted(o.y for o in ref), abs=1.5)
        photo = cv2.rotate(photo, cv2.ROTATE_90_CLOCKWISE)


def test_lost_ambiguous_mirrored():
    img = board_demo()
    with pytest.raises(ValueError):
        locate(cv2.flip(img, 1))
    cv2.rectangle(img, (250, 220), (298, 268), MARKS[0][2], -1)
    with pytest.raises(ValueError):
        locate(img)
    img[:100] = 0
    with pytest.raises(ValueError):
        locate(img)


def test_evidence():
    frame = board_demo()
    a, b, c = identify(frame, locate(frame), False, wide=True)[0]
    target = replace(a, x=235, y=115)
    assert changed([(1, a)], [(1, replace(a, x=a.x + 6))])
    assert changed([(1, c)], [(1, replace(c, yaw=c.yaw + 12))]) or c.shape == "koło"
    observer = Observer()
    observer.remember([(1, a)], 1, (235, 115))
    assert "Brak" in observer.update([], False)
    for i in range(3):
        msg = observer.update([(2, target)], False)
        assert ("zgodne" in msg) == (i == 2)
    for _ in range(3):
        msg = observer.update([(1, a), (3, b)], True)
    assert "rozsypanie" in msg


def test_retry():
    calls = []

    def plan(items, *_):
        calls.append(items)
        if items[0] == 1:
            raise ValueError("Zajęty cel")
        return items

    assert retry([1, 2], None, "color", lambda: False, plan) == ([2, 1], True)
    assert len(calls) == 2
    with pytest.raises(ValueError):
        retry([1, 2], None, "color", lambda: True, plan)
    assert len(calls) == 3


def test_full_plate():
    from host.config import load_config
    from host.ik import solve_tip_2d
    from host.vision.platform import HEIGHT, RADIUS, WIDTH

    cfg = load_config()
    assert (WIDTH, HEIGHT) == (445, 730)
    for r, valid in [(RADIUS, True), (367.2, True), (367.4, False)]:
        ik = solve_tip_2d(r, 7.5, desired_pitch_deg=-90, cfg=cfg)
        assert bool(ik.reachable and ik.within_limits) == valid
    img = board_demo()
    cv2.circle(img, (440, 230), 26, (53, 65, 225), -1)
    cv2.circle(img, (180, 730), 26, (53, 65, 225), -1)
    items, mat = identify(img, locate(img), False, wide=True)
    assert mat.shape[:2] == (1460, 730)
    assert len(items) == 4
    assert any(abs(o.x - 140) < 1 and abs(o.y - 250) < 1 for o in items)

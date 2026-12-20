from dataclasses import replace

import cv2
import numpy as np
import pytest

from host.config import load_config

from .vision import Profile, Tracker, automatic, calibrate, demo, grasp_points, identify, playback


def board_frames():
    board = (np.indices((7, 10)).sum(axis=0) % 2 * 255).astype("uint8")
    board = cv2.resize(board, (500, 350), interpolation=cv2.INTER_NEAREST)
    k = np.array([[750.0, 0, 400], [0, 750, 300], [0, 0, 1]])
    for i in range(8):
        rot = np.array([0.32 * np.sin(i), 0.31 * np.cos(i), 0.1 * np.sin(i * 3)])
        offset = np.array([-5.0 + np.cos(i), -3.5 + np.sin(i), 14.0 + i / 2])
        points = np.float64([[0, 0, 0], [10, 0, 0], [10, 7, 0], [0, 7, 0]])
        dst = cv2.projectPoints(points, rot, offset, k, None)[0].astype("float32")
        hom = cv2.getPerspectiveTransform(np.float32([[0, 0], [500, 0], [500, 350], [0, 350]]), dst)
        yield cv2.cvtColor(cv2.warpPerspective(board, hom, (800, 600), borderValue=155), cv2.COLOR_GRAY2BGR)


def test_lens():
    p, rms = calibrate(board_frames())
    assert rms < 1
    assert p.matrix[0][0] == pytest.approx(750, rel=0.06)
    assert p.correct(next(board_frames())).shape == (600, 800, 3)
    with pytest.raises(ValueError):
        calibrate([next(board_frames())] * 6)


def test_perspective_profile():
    img, src = demo()
    dst = np.float32([[40, 40], [580, 10], [608, 610], [71, 650]])
    frame = cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32(src), dst), (650, 690))
    p = Profile((650, 690), dst.tolist())
    p = Profile.loads(p.dumps(), frame)
    items, _ = identify(p.correct(frame), p.corners, False)
    assert [i.x for i in items] == pytest.approx([110, 175, 231], abs=1)
    with pytest.raises(ValueError):
        p.correct(img)
    with pytest.raises(ValueError):
        Profile.loads(Profile(p.size, p.corners[::-1]).dumps(), frame)
    with pytest.raises(ValueError):
        Profile(p.size, p.corners, [[0]], []).correct(frame)


def test_video_ids(tmp_path):
    path = str(tmp_path / "track.avi")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 25, (480, 600))
    assert out.isOpened()
    for i in range(12):
        frame, corners = demo()
        frame[:] = 225
        if i not in (5, 6):
            cv2.circle(frame, (75 + 15 * i, 420), 25, (0, 0, 245), -1)
        cv2.circle(frame, (280 - 15 * i, 300), 25, (0, 0, 245), -1)
        out.write(frame)
    out.release()
    cap = cv2.VideoCapture(path)
    tracker = Tracker()
    for i in range(12):
        ok, img = cap.read()
        assert ok
        tracked = dict(tracker.update(identify(img, corners, False)[0]))
        assert tracked[2].x == pytest.approx(170 - i * 7.5, abs=1.5)
        if i not in (5, 6):
            assert tracked[1].x == pytest.approx(67.5 + i * 7.5, abs=1.5)
    cap.release()
    for _ in range(5):
        tracker.update([])
    assert not tracker.tracks


def test_jenga_grip():
    items, _ = identify(*demo(True), True)
    assert len(items) == 2
    for item in items:
        a, b = grasp_points(item)
        assert np.linalg.norm(a - b) == pytest.approx(75.0)
        assert np.allclose((a + b) / 2, [item.x, item.y])


@pytest.mark.parametrize("mode", ["color", "shape", "stack"])
def test_end_to_end(mode):
    items, _ = identify(*demo(mode == "stack"), mode == "stack")
    batches = automatic(items, load_config(), mode)
    assert len(batches) == len(items)
    assert all(len(scene) == len(items) for _, _, scene, _ in playback(batches))
    final = batches[-1][-1][2]
    if mode == "stack":
        assert [b.z for b in final] == [0, 15]
        assert all(b.x == 160 and b.y == 95 for b in final)
    else:
        assert [o.x for o in final] == ([235, 115, 175] if mode == "color" else [175, 115, 235])
        assert all(o.y == 115 for o in final)


def test_rejection():
    items, _ = identify(*demo(True), True)
    with pytest.raises(ValueError):
        automatic([items[0], replace(items[1], x=160, y=95)], load_config(), "stack")
    with pytest.raises(InterruptedError):
        automatic(items, load_config(), "stack", lambda: True)

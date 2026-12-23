from types import SimpleNamespace as Obj

import numpy as np
import pytest

from host.config import load_config
from host.main import main
from host.vision.tracking import HandTracker, WristControl, load_profile, save_profile


def hands(*names, x=0.5, score=0.98):
    return Obj(
        hand_landmarks=[[Obj(x=x, y=0.5, z=0.0)] * 21 for _ in names],
        handedness=[[Obj(category_name=name, score=score)] for name in names],
    )


def test_select_stable_side():
    t = HandTracker("auto", True, 0.5)
    for i, side in enumerate(["Left", "Left", "Right", "Right", "Right"]):
        assert t.select(hands(side), i / 30) is None
    assert t.select(hands("Right"), 0.2) is not None
    assert t.select(hands("Right", "Left"), 0.23) is not None
    assert t.select(hands("Left"), 0.25) is None
    assert t.select(hands("Left"), 2) is None


def test_reject_jump_and_recover():
    t = HandTracker("right", False, 0.5)
    for i in range(4):
        result = t.select(hands("Left"), i / 30)
    assert result is not None
    assert t.select(hands("Left", x=0.9), 0.15) is None
    assert "SKOK" in t.message
    for i in range(4):
        result = t.select(hands("Left", x=0.9), 1 + i / 30)
    assert result is not None


@pytest.mark.parametrize(
    "sample",
    [
        hands("Right", "Left"),
        hands("Right", "Right"),
        hands("Left", score=0.2),
        hands("Right", x=np.nan),
        hands(),
    ],
)
def test_ambiguous_or_missing(sample):
    t = HandTracker("auto", True, 0.5)
    for i in range(6):
        assert t.select(sample, i / 30) is None


def test_profile_precision(tmp_path):
    p = tmp_path / "profil.json"
    corners = [[0.25, 0.25], [0.75, 0.75]]
    save_profile(p, corners)
    with pytest.raises(FileExistsError):
        save_profile(p, corners)
    ctrl = WristControl(load_config(), load_profile(p))
    lm = np.zeros((21, 3), dtype=float)
    lm[0, :2] = [0.4, 0.6]
    normal, _ = ctrl.transform(lm)
    ctrl.toggle()
    np.testing.assert_allclose(ctrl.transform(lm)[0], normal)
    lm[:, 0] += 0.1
    precise, _ = ctrl.transform(lm)
    assert precise[0, 0] - normal[0, 0] == pytest.approx(0.1 * 0.7 / 0.5 * 0.3)
    np.testing.assert_allclose(precise - precise[0], lm - lm[0])
    ctrl.toggle()
    np.testing.assert_allclose(ctrl.transform(lm)[0], precise)
    lm[0, 0] = 2
    assert ctrl.transform(lm)[1]


@pytest.mark.parametrize(
    "args", [["--sensitivity", "nan"], ["--calibrate", "p.json"], ["--hand", "right", "--replay", "test.npy"]]
)
def test_bad_flags_before_usb(args, monkeypatch):
    monkeypatch.setattr("host.main.SerialLink.connect", lambda *a, **k: pytest.fail("USB"))
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_invalid_profile(tmp_path):
    path = tmp_path / "profile.json"
    for content in ["{}", "[[0, 0],[0.12,1]]", "[[0,0],[1,NaN]]", "null"]:
        path.write_text(content)
        with pytest.raises(ValueError):
            load_profile(path)


def test_calibration_live_without_hardware(tmp_path, monkeypatch):
    import sys
    from unittest.mock import Mock

    import cv2

    from host.main import run_live

    model = tmp_path / "fake.task"
    model.write_bytes(b"test")
    output = tmp_path / "user.json"
    camera = Mock()
    camera.read.side_effect = lambda: (True, np.zeros((480, 640, 3), dtype=np.uint8))
    mp = Mock()
    detector = mp.tasks.vision.HandLandmarker.create_from_options.return_value
    samples = []
    for pos in [0.25] * 4 + [0.35, 0.45, 0.55, 0.65, 0.75]:
        sample = hands("Right", x=pos)
        for point in sample.hand_landmarks[0]:
            point.y = pos
        samples.append(sample)
    detector.detect_for_video.side_effect = samples
    monkeypatch.setitem(sys.modules, "mediapipe", mp)
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: camera)
    monkeypatch.setattr(cv2, "imshow", lambda *_: None)
    monkeypatch.setattr(cv2, "destroyAllWindows", lambda: None)
    keys = iter([0, 0, 0, ord("1"), 0, 0, 0, 0, ord("2")])
    monkeypatch.setattr(cv2, "waitKey", lambda _: next(keys))
    run_live(load_config(), dry_run=True, model_path=model, calibrate=output)
    np.testing.assert_allclose(load_profile(output), [[0.25, 0.25], [0.75, 0.75]])
    camera.release.assert_called_once()
    detector.close.assert_called_once()

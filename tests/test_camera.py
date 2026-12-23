import numpy as np
import pytest

from host.config import load_config
from host.vision.camera import FrozenWatch, _open_camera, camera_mode

cv2 = pytest.importorskip("cv2")


class Cap:
    """Atrapa: set() może zwracać True mimo braku zmiany, zwracać False albo zgłaszać błąd."""

    def __init__(self, values, answer=True):
        self.values = values
        self.answer = answer
        self.count = 0

    def isOpened(self):
        return True

    def release(self):
        pass

    def set(self, prop, value):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def get(self, prop):
        return self.values.get(prop, 0.0)

    def getBackendName(self):
        return "DSHOW"

    def read(self):
        self.count += 1
        return True, np.full((480, 640, 3), self.count % 250, np.uint8)


def values(width=640, height=480, fps=30.0, buffer=1.0, code="MJPG"):
    return {
        cv2.CAP_PROP_FRAME_WIDTH: width,
        cv2.CAP_PROP_FRAME_HEIGHT: height,
        cv2.CAP_PROP_FPS: fps,
        cv2.CAP_PROP_BUFFERSIZE: buffer,
        cv2.CAP_PROP_FOURCC: float(cv2.VideoWriter_fourcc(*code)) if code else 0.0,
    }


def test_mode_is_read_back():
    mode = camera_mode(cv2, Cap(values()), load_config())
    assert (mode.width, mode.height, mode.fps, mode.fourcc, mode.backend) == (640, 480, 30, "MJPG", "DSHOW")
    assert not mode.rejected and str(mode) == "640×480 • 30 FPS • MJPG • DSHOW"


def test_accepted_set_does_not_hide_other_mode():
    # set() zwraca True, ale strumień ma inny tryb.
    mode = camera_mode(cv2, Cap(values(1280, 720, 10.0, 4.0)), load_config())
    assert mode.rejected == ("rozdzielczość", "FPS", "bufor 1 klatki") and mode.buffer == 4


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
def test_unknown_values(bad):
    mode = camera_mode(cv2, Cap(values(fps=bad, buffer=bad, code="")), load_config())
    assert mode.fps == 0 and mode.buffer is None and mode.fourcc == ""
    assert mode.rejected == ("bufor 1 klatki",) and "FPS nieznane" in str(mode)


@pytest.mark.parametrize("answer", [False, RuntimeError("brak"), cv2.error("brak")])
def test_rejected_settings_do_not_stop_camera(monkeypatch, answer):
    cap = Cap(values(buffer=0.0), answer)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: cap)
    assert _open_camera(cv2, 0, load_config()) is cap and cap.read()[0]


def test_frozen_watch():
    rng = np.random.default_rng(1)
    a, b = rng.integers(0, 255, (2, 48, 64, 3), np.uint8)
    w = FrozenWatch()
    assert not w.frozen(5.0)
    assert w.update(a, 0.0) and not w.update(a.copy(), 0.99) and not w.frozen(0.99)
    assert w.frozen(1.0)
    b2 = a.copy()
    b2[0, 0, 0] ^= 1  # jeden piksel wystarczy
    assert w.update(b2, 1.1) and not w.frozen(1.2) and w.update(b, 1.3)


def test_watch_copies_reused_buffer():
    # OpenCV może oddawać ten sam bufor z nową zawartością.
    w, frame = FrozenWatch(), np.zeros((4, 4), np.uint8)
    w.update(frame, 0.0)
    frame[0, 0] = 1
    assert w.update(frame, 0.1)


def test_compare_backends(monkeypatch, capsys, tmp_path):
    import json

    from tools import compare_cameras as cc

    clock = iter(range(0, 10**12, 40_000_000)).__next__
    r = cc.measure(
        type("Cv", (), {**vars(cv2), "VideoCapture": lambda *_: Cap(values())}),
        load_config(),
        0,
        "auto",
        50,
        clock=clock,
    )
    assert r["fps"] == pytest.approx(25) and r["gap_p95_ms"] == pytest.approx(40)
    assert r["n"] == 49 and r["repeated"] == 0 and r["size"] == [640, 480]

    class Closed(Cap):
        def isOpened(self):
            return False

    monkeypatch.setattr(
        cv2, "VideoCapture", lambda _, api: Closed({}) if api == cv2.CAP_MSMF else Cap(values())
    )
    path = tmp_path / "kamera.json"
    assert cc.main(["--backends", "dshow", "msmf", "--frames", "30", "--json", str(path)]) == 0
    assert "msmf: nie otwarto kamery" in capsys.readouterr().out
    assert len(json.loads(path.read_text(encoding="utf-8"))["results"]) == 2
    assert cc.main(["--backends", "msmf", "--frames", "30"]) == 1


def test_live_stops_on_frozen_picture(monkeypatch, tmp_path):
    """Powtarzana klatka z widoczną dłonią zatrzymuje ramię."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    from host.runtime import live

    mp = Mock()
    monkeypatch.setitem(__import__("sys").modules, "mediapipe", mp)
    model = tmp_path / "model.task"
    model.write_bytes(b"x")
    detector = mp.tasks.vision.HandLandmarker.create_from_options.return_value
    detector.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[], hand_world_landmarks=[], handedness=[]
    )

    frame = np.zeros((480, 640, 3), np.uint8)
    cap = Mock()
    cap.read.side_effect = lambda: (True, frame.copy())
    monkeypatch.setattr(live, "_open_camera", lambda *_: cap)
    now = [0.0]

    def tick():
        now[0] += 0.05
        return now[0]

    monkeypatch.setattr(live.time, "monotonic", tick)
    link = Mock(
        stopped=False,
        interlock=False,
        connected=True,
        last_status=None,
        pwm_fault=False,
        awaiting_operator=False,
        last_error=None,
    )
    link.poll_responses.return_value = []
    link.send_stop.side_effect = lambda: setattr(link, "stopped", True)
    seen = []

    def key(_):
        seen.append(link.stopped)
        return ord("q") if link.stopped or len(seen) > 200 else 255

    for name in ("imshow", "destroyAllWindows", "namedWindow"):
        monkeypatch.setattr(cv2, name, lambda *a, **k: None, raising=False)
    monkeypatch.setattr(cv2, "waitKey", key)
    live.run_live(load_config(), model_path=model, serial_link=link)
    assert seen[0] is False and seen[-1] is True and len(seen) < 100

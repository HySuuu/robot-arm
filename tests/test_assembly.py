from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np
import pytest

from host.config import load_config
from host.runtime.session import Session
from host.simulation.assembly import TOOL, assembly, contacts, draw_model, mesh, overlap, reach, rotation
from host.stand import THICK

CFG = load_config()


def test_stl_assembly():
    parts, tip, width = assembly(CFG.rest_angles, CFG)
    assert len(parts) == 20
    assert len(parts.bounds) == 20
    assert not contacts(parts)
    assert width == pytest.approx(47.5)
    assert np.isfinite(tip).all()
    assert min(parts["podstawa_dol"][:, :, 2].flat) == THICK


@pytest.mark.parametrize("roll", [0, 90, 180])
@pytest.mark.parametrize("grip", [9, 90, 171])
def test_jaw_spacing(roll, grip):
    angles = [90, 90, 90, 90, roll, grip]
    parts, tip, width = assembly(angles, CFG)
    np.testing.assert_allclose(tip, [180 + TOOL, 0, 309.15 + THICK], atol=1e-5)
    axis = rotation(0, roll - 90)[:, 1]
    front = parts["szczeka_przednia"].reshape(-1, 3)
    rear = parts["szczeka_tylna"].reshape(-1, 3)
    front = front[front[:, 0] > tip[0] - 8]
    rear = rear[rear[:, 0] > tip[0] - 8]
    assert (rear @ axis).min() - (front @ axis).max() == pytest.approx(width, abs=0.01)


def test_rotated_boxes():
    axes = rotation(2, 45)
    size = np.array([4.0, 0.5, 1.0])
    first = np.zeros(3), axes, size
    assert not overlap(first, (axes[:, 1] * 1.1, axes, size))
    assert overlap(first, (axes[:, 1] * 0.8, axes, size))


def test_table_and_base():
    assert any(b == "stol" for a, b in contacts(assembly([90, 15, 120, 90, 90, 90], CFG)[0]))
    assert any(b.startswith("podstawa") for a, b in contacts(assembly([90, 90, 135, 0, 90, 90], CFG)[0]))


def test_cloud_and_render():
    xyz = reach(CFG.kinematics, tuple(tuple(pair) for pair in CFG.joint_limits[:4]))
    assert len(xyz) > 10000 and np.all(xyz[:, 2] >= 0)
    assert np.max(np.linalg.norm(xyz - [0, 0, 109.15 + THICK], axis=1)) <= 558.851
    plain, _ = draw_model(CFG.rest_angles, CFG)
    cloud, _ = draw_model(CFG.rest_angles, CFG, cloud=True)
    assert cloud.shape == (640, 860, 3) and np.count_nonzero(plain != cloud) > 1000


def test_corrupt_mesh(monkeypatch, tmp_path):
    monkeypatch.setattr("host.simulation.assembly.STL", tmp_path)
    (tmp_path / "broken.stl").write_bytes(b"bad")
    with pytest.raises(ValueError):
        mesh("broken")


def test_stop_priority():
    s = Session()
    s.commands.put("resume")
    s.stop()
    assert s.command() == "stop"
    assert s.command() is None
    s.quit.set()
    assert s.command() == "quit"


@pytest.mark.parametrize("port", ["", "COM5"])
def test_worker(monkeypatch, port):
    link = Mock(connected=True)
    init = Mock(return_value=link)
    live = Mock(side_effect=RuntimeError("brak obrazu"))
    monkeypatch.setattr("host.runtime.session.resolve_model_path", Mock())
    monkeypatch.setattr("host.runtime.session.SerialLink.from_config", init)
    monkeypatch.setattr("host.runtime.session.run_live", live)
    s = Session()
    s.start(CFG, port)
    s.thread.join(2)
    assert not s.thread.is_alive()
    assert s.error == "brak obrazu"
    assert live.call_args.kwargs["dry_run"] is (not port)
    if port:
        assert link.method_calls == [
            call.connect(),
            call.send_stop(),
            call.send_stop(),
            call.close(go_home=False),
        ]
    else:
        init.assert_not_called()


def test_camera_bridge(monkeypatch, tmp_path):
    import sys

    import cv2

    from host.main import run_live
    from host.serial_link import SerialLink

    mp = Mock()
    monkeypatch.setitem(sys.modules, "mediapipe", mp)
    model = tmp_path / "model.task"
    model.write_bytes(b"stub")
    sample = np.load("tests/data/przyklad_dlon.npy")[0]
    points = [SimpleNamespace(x=x, y=y, z=z) for x, y, z in sample]
    detector = mp.tasks.vision.HandLandmarker.create_from_options.return_value
    detector.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[points], handedness=[[SimpleNamespace(category_name="Right", score=1)]]
    )
    cap = Mock()
    cap.read.side_effect = lambda: (True, np.zeros((240, 320, 3), np.uint8))
    monkeypatch.setattr(cv2, "VideoCapture", lambda _: cap)
    link = SerialLink(port="COM5")
    link.connected = link.stopped = True
    sent = []
    monkeypatch.setattr(link, "_write_line", lambda x: sent.append(x) or True)
    commands = iter([None, None, None, "resume", None, "stop", None, "quit"])
    s = Session()
    s.command = lambda: next(commands)
    run_live(CFG, model_path=model, serial_link=link, session=s, status_hz=0)
    assert sent[0] == "<R>" and sent[-1] == "<S>"
    assert len([x for x in sent if "," in x]) == 1
    assert s.latest[4]
    detector.close.assert_called_once()
    cap.release.assert_called_once()


def test_studio_navigation_without_display(monkeypatch):
    from host import studio

    class Variable:
        def __init__(self, value=None):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    for key in ["DoubleVar", "BooleanVar", "StringVar", "IntVar"]:
        monkeypatch.setattr(studio.tk, key, Variable)
    for key in ["Button", "PhotoImage", "Label", "Listbox", "Canvas"]:
        monkeypatch.setattr(studio.tk, key, Mock())
    for key in [
        "Frame",
        "Notebook",
        "Checkbutton",
        "Button",
        "Scale",
        "Label",
        "Progressbar",
        "Combobox",
        "Style",
        "Separator",
        "Entry",
    ]:
        monkeypatch.setattr(studio.ttk, key, Mock())
    root = Mock()
    root.winfo_screenheight.return_value = 768
    root.winfo_screenwidth.return_value = 1366
    studio.ttk.Style.return_value.theme_names.return_value = []
    app = studio.Studio(root)
    app.step()
    assert app.progress.get() == pytest.approx(1 / 180)
    app.seek(SimpleNamespace(x=50, widget=SimpleNamespace(winfo_width=lambda: 100)))
    assert 0.49 < app.progress.get() < 0.52
    app.scale(5)
    assert app.zoom == 3
    app.press(SimpleNamespace(x=0, y=0))
    az_before = app.values[6].get()
    app.drag(SimpleNamespace(x=40, y=500))
    assert app.values[6].get() < az_before
    assert app.values[-1].get() == 85
    app.reset()
    assert app.progress.get() == 0
    assert app.live.session is None
    app.tabs.select.return_value = str(app.show.panel)
    app.show.add()
    app.show.add()
    app.show.start()
    assert app.show.timer is not None
    app.show.festival()
    assert app.prop is not None and app.show.repeat
    app.tabs.select.return_value = "live"
    app.tab_changed(None)
    assert app.prop is None and app.show.timer is None
    app.show.start(75)
    assert app.show.rows is None


def test_live_panel_poll_schedules_after_draw_and_throttles(monkeypatch):
    from queue import SimpleQueue

    import numpy as np

    from host.ui import live_panel

    order = []
    panel = object.__new__(live_panel.LivePanel)
    panel._last_draw = 0.0
    panel._draw_cost = 0.0
    panel._drawn_angles = None
    panel.closing = False
    panel.calibration = None
    panel.shown = None
    panel.video = Mock()
    panel.info = Mock()
    panel.force = {}
    panel.reported = Mock()
    panel.reported.get.return_value = False
    panel.app = Mock()
    panel.app.values = [Mock() for _ in range(6)]
    panel.app.tabs.select.return_value = "other"
    panel.app.has_warning = False
    panel.app.draw.side_effect = lambda: order.append("draw")
    panel.app.root.after.side_effect = lambda ms, fn: order.append(f"after:{ms}")

    monkeypatch.setattr(live_panel.tk, "PhotoImage", lambda **kw: Mock())

    session = SimpleNamespace(
        waypoints=SimpleQueue(),
        thread=SimpleNamespace(is_alive=lambda: True),
        notice="",
        latest=(
            np.zeros((120, 160, 3), dtype=np.uint8),
            [90.0, 75.0, 110.0, 90.0, 90.0, 90.0],
            None,
            "Podgląd",
            False,
            "DLON",
            25.0,
        ),
    )
    panel.session = session

    panel.poll()
    # after() musi zostać zaplanowane PO draw(), nie przed nim
    assert order == ["draw", "after:40"]

    # Kolejna klatka z tymi samymi kątami aktualizuje wideo, ale nie przerysowuje ciężkiego 3D
    order.clear()
    session.latest = (
        np.zeros((120, 160, 3), dtype=np.uint8),
        [90.0, 75.0, 110.0, 90.0, 90.0, 90.0],
        None,
        "Podgląd",
        False,
        "DLON",
        25.0,
    )
    panel.poll()
    assert order == ["after:40"]

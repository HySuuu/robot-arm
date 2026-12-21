import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDockWidget

from .window import QApplication, QSettings, Qt, Studio


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    return a


@pytest.fixture
def window(tmp_path, app):
    w = Studio(QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat))
    w.resize(1024, 600)
    w.show()
    w.enter()
    app.processEvents()
    yield w
    w.console.halt()
    w.saved = w.snapshot()
    w.close()


def test_edit(window):
    w = window
    s = w.sliders[0][1]
    s.setSliderDown(True)
    s.setValue(60)
    s.setValue(50)
    s.setSliderDown(False)
    assert w.history.count() == 1
    assert w.q[0] == 50
    QTest.keyClick(w, Qt.Key_Z, Qt.ControlModifier)
    assert w.q[0] == 90
    QTest.keyClick(w, Qt.Key_Y, Qt.ControlModifier)
    assert w.q[0] == 50
    w.edit_rows([w.q.copy(), w.cfg.rest_angles.copy()])
    w.move_row(-1)
    assert w.rows[0][0] == 90
    w.replace_row()
    assert w.rows[0][0] == 50
    w.remove()
    assert len(w.rows) == 1
    w.history.undo()
    assert len(w.rows) == 2


def test_load(window, tmp_path):
    w = window
    w.edit_rows([w.q.copy()])
    p = str(tmp_path / "Łódź.json")
    w.write(p)
    assert w.recent() == [p]
    w.load(p)
    assert w.q == w.rows[0]
    bad = tmp_path / "bad.json"
    bad.write_text('{"rows":[[1]],"pose":[90,75,110,90,90,90]}')
    with pytest.raises(ValueError):
        w.load(str(bad))
    assert w.q == w.rows[0] and w.recent() == [p]


def test_layout(window, app):
    w = window
    d = w.findChild(QDockWidget, "Sekwencja")
    w.addDockWidget(Qt.BottomDockWidgetArea, d)
    w.theme(False)
    w.welcome()
    w.close()
    w2 = Studio(w.settings)
    w2.show()
    w2.enter()
    app.processEvents()
    assert not w2.dark
    assert w2.dockWidgetArea(w2.findChild(QDockWidget, "Sekwencja")) == Qt.BottomDockWidgetArea
    w2.reset_layout()
    assert w2.dockWidgetArea(w2.findChild(QDockWidget, "Sekwencja")) == Qt.RightDockWidgetArea
    w2.close()


@pytest.mark.parametrize("size", [(800, 500), (1366, 768), (1920, 1080)])
def test_render(window, app, size):
    w = window
    w.resize(*size)
    app.processEvents()
    w.view.render_pose()
    assert not w.view.pixmap().isNull()
    assert w.view.width() >= 120 and w.view.height() >= 100
    assert w.width() <= size[0] and w.height() <= size[1]
    w.icons["Pełny ekran"].trigger()
    assert w.isFullScreen()
    w.icons["Pełny ekran"].trigger()
    assert not w.isFullScreen()


def test_play(window):
    w = window
    w.play([(w.q, 0.3), (w.q, 0.1)])
    assert w.timer.isActive()
    w.icons["Stop"].trigger()
    assert not w.timer.isActive()


def test_cancel(window, monkeypatch):
    w = window
    w.change(w.q, [91, *w.q[1:]])
    monkeypatch.setattr(w, "confirm", lambda: False)
    assert not w.close()
    assert w.isVisible()


def test_r2(window):
    from host.simulation.show import jenga

    from .offline import playback

    rows = jenga(window.cfg)
    assert list(playback(rows, window.cfg))[-1][0] == rows[-1][1:]
    window.options["stl"].setChecked(False)
    window.view.render_pose()
    assert window.view.frame.width() == 860


def test_no_gl(window, monkeypatch):
    import sys

    window.cad.shutdown()
    monkeypatch.setitem(sys.modules, "studio3.renderer", None)
    window.view.render_pose()
    assert not window.cad.active and window.cad.cpu.isChecked()
    assert window.view.frame.width() == 860


def test_switch(window):
    pytest.importorskip("moderngl")
    window.draw()
    assert window.cad.active, window.cad.error
    window.cad.cpu.setChecked(True)
    window.draw()
    assert not window.cad.active and window.view.frame.width() == 860
    window.cad.cpu.setChecked(False)
    window.draw()
    assert window.cad.active
    window.cad.explode.setChecked(True)
    window.draw()
    assert len(window.cad.r.labels) == 20


def test_physics_report(window):
    pytest.importorskip("pybullet")
    import json

    from .lab import Lab, Run

    d = Lab(window)
    d.mode.setCurrentIndex(1)
    d.job = Run(1, dict(acceleration=4), window.cfg)
    d.job.run()
    assert not d.job.error
    d.complete()
    d.slider.setValue(12)
    assert len(d.job.frames) == 24 and not d.preview.pixmap().isNull()
    data = json.loads(d.report())
    assert data["wyniki"]["kontakt"] and data["przebieg"][-1][0] == 1
    assert d.graph.pixmap().width() == 480
    d.close()


def test_motion_map(window):
    import numpy as np

    from .motion import Compute

    pytest.importorskip("moderngl")
    job = Compute(window.cfg, dict(kind="map", margin=5), [])
    job.result = np.array([[150.0, 50.0, 140.0, 6.0, 1.0], [230.0, 10.0, 160.0, 12.0, 0.0]])
    window.draw()
    assert window.cad.active
    window.motion.show(job)
    window.draw()
    assert window.cad.r.points == 2
    assert window.motion.table()[1].shape == (2, 5)
    window.motion.clear()
    window.draw()
    assert window.cad.r.points == 0


def test_plan_preview(window):
    from .motion import Compute

    job = Compute(
        window.cfg,
        dict(kind="line", margin=5, weight=0.5, start=[155, -85, 2], end=[155, 85, 2], control=[185, 0, 42]),
        [],
    )
    job.run()
    assert not job.error
    window.motion.show(job)
    window.stop()
    window.draw()
    header, data = window.motion.table()
    assert len(header.split(";")) == data.shape[1]
    assert data[-1, 0] == pytest.approx(job.result.duration)
    assert not window.rows
    window.cad.cpu.setChecked(True)
    window.view.render_pose()
    assert window.view.frame.width() == 860


def test_vision_dialog(window):
    from .vision_ui import Vision, transfer

    d = Vision(window)
    d.example()
    assert d.table.rowCount() == 3
    d.reset()
    for xy in ((0, 0), (480, 0), (480, 600), (0, 600)):
        d.corner(*xy)
    assert d.scene.isEnabled()
    d.finish(None)
    transfer(window, d.selected, None)
    assert len(window.objects) == 3 and window.objects[0].color == "niebieski"
    window.draw()
    d.close()


def test_sort_interrupt(window):
    from .vision import demo, identify
    from .vision_ui import transfer

    items, _ = identify(*demo(), False)
    batch = [(window.q, 0.1, items, 1)]
    transfer(window, items, [batch])
    assert window.motion.payload is not None
    window.stop()
    assert window.motion.payload is None and window.objects == items


def test_camera_feed(window, monkeypatch):
    from . import vision_ui
    from .vision import demo

    frame, _ = demo()

    class Camera:
        released = False

        def read(self):
            vision_ui.QThread.msleep(5)
            return True, frame

        def release(self):
            self.released = True

    source = Camera()
    monkeypatch.setattr(vision_ui, "_open_camera", lambda *_: source)
    d = vision_ui.Vision(window)
    d.toggle()
    try:
        for _ in range(100):
            if d.camera.latest is not None:
                break
            vision_ui.QThread.msleep(5)
        d.poll()
        assert d.setting
        for x, y in [(0, 0), (480, 0), (480, 600), (0, 600)]:
            d.corner(x, y)
        assert len(d.tracks) == 3
        d.toggle()
        assert source.released
    finally:
        d.close()


def test_console(window, app):
    w = window
    w.open_console()
    c = w.console
    c.run()
    assert w.timer.isActive(), c.status.text()
    c.halt()
    c.tabs.setCurrentIndex(1)
    app.processEvents()
    c.toggle()
    q = w.q.copy()
    QTest.keyPress(c, Qt.Key_D)
    c.tick()
    QTest.keyRelease(c, Qt.Key_D)
    assert w.q[0] > q[0]
    c.toggle()
    c.add("Nagranie")
    c.save()
    c.blocks.clear()
    c.load()
    assert c.rows()[-1][0] == "Nagranie" and c.track[-1] == w.q
    c.run()
    QTest.keyClick(c, Qt.Key_Escape)
    assert not w.timer.isActive()


def test_profiles(window):
    c = window.console
    c.users.setCurrentText("Test")
    c.boxes[0].setValue(0.22)
    c.apply()
    assert window.gesture_cfg.mapping.base_x.src[0] == 0.22
    c.users.setCurrentIndex(0)
    c.select()
    assert window.gesture_cfg == window.cfg


def test_controller_axes():
    from .control import axes

    class Device:
        def get_axis(self, i):
            return [16384, -16384, 0, 0, 0, 16384][i]

        def get_button(self, i):
            return i == 9

    assert axes(Device()) == [0.5, 0.5, 0, 0, -1, 0.5]


def test_documents(window, tmp_path, monkeypatch):
    from .vision import demo, identify

    w = window
    w.objects, _ = identify(*demo(), False)
    w.edit_rows([w.q.copy(), w.q.copy()], [0.35, 1.5])
    w.console.restore([["Nagranie", "A"], ["Nagranie", "B"]], {"A": [w.q], "B": [[95, *w.q[1:]]]})
    w.options["wires"].setChecked(False)
    w.view.zoom = 1.6
    if w.cad.active:
        w.cad.r.camera.span = 480
    old = w.snapshot()
    w.projects.backup()
    backup = w.projects.docs[0]["backup"]
    assert backup.exists()
    w.projects.new()
    assert not w.rows and not w.objects and not w.console.clips
    w.projects.tabs.setCurrentIndex(0)
    assert w.snapshot() == old
    w.load(backup, recovered=True)
    assert w.saved is None and w.snapshot() == old
    path = tmp_path / "Próba.robotarm"
    w.write(path)
    w.load(path)
    assert w.snapshot() == old
    assert w.times == [0.35, 1.5]
    assert w.objects[0].bgr
    monkeypatch.setattr(w, "confirm", lambda: True)
    w.projects.close(0)
    assert not backup.exists()
    assert w.close()


def test_import_r2(window, tmp_path):
    from dataclasses import asdict
    import json

    from host.simulation.workbench import SHAPES, Obstacle

    p = tmp_path / "moves.json"
    q = window.q.copy()
    p.write_text(json.dumps([[0.5, *q], [2, 100, *q[1:]]]))
    window.load(p)
    assert window.times == [0.5, 2] and window.rows[1][0] == 100
    o = Obstacle(SHAPES[0], 200, 30, 0, 20, 20, 30, 0)
    p.write_text(json.dumps(dict(version=1, objects=[asdict(o)])))
    window.load(p)
    assert window.objects == [o]
    p.write_text(json.dumps(dict(pose=q, rows=[q])))
    window.load(p)
    assert window.rows == [q] and window.times == [window.delay / 1000]


def test_reject_before_motion(window):
    q = window.q.copy()
    errors = []
    window.failed.connect(errors.append)
    assert not window.play([([100, *q[1:]], 0.2), ([500, *q[1:]], 0.2)])
    assert errors and not window.timer.isActive() and window.q == q


def test_reject_corrupt_document(window, tmp_path):
    import json

    d = json.loads(window.snapshot())
    p = tmp_path / "broken.robotarm"
    for key, value in [
        ("version", 2),
        ("times", [1]),
        ("objects", [{}]),
        ("clips", {"bad": [[500] * 6]}),
        ("blocks", [["bad", ""]]),
    ]:
        p.write_text(json.dumps({**d, key: value}))
        with pytest.raises(ValueError):
            window.load(p)
    assert window.projects.tabs.count() == 1


def test_close_last_tab(window):
    window.projects.close(0)
    assert window.projects.tabs.count() == 1
    assert window.projects.index == 0


def test_blocked_approach(window, monkeypatch):
    from .planner import Planner

    q = window.q.copy()
    monkeypatch.setattr(Planner, "edge", lambda self, a, b: b[0] < 100)
    assert window.play([([120, *q[1:]], 0.2)], collision=False) == 0
    assert window.q == q and not window.timer.isActive()


def test_version():
    from pathlib import Path
    import tomllib

    from . import __version__

    assert (
        tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text("utf8"))["project"]["version"]
        == __version__
    )


def test_physics_report_suite(window):
    import json

    pytest.importorskip("pybullet")
    from .lab import Lab, Run

    d = Lab(window)
    q = [*window.q[:5], 45]
    for index, args in [
        (0, dict(q=q, backlash_deg=1, delay_ms=25)),
        (3, dict(q=q, target=[105, *q[1:]], seconds=0.6)),
        (4, dict(force=0, levels=3)),
    ]:
        d.mode.setCurrentIndex(index)
        d.job = Run(index, args, window.cfg)
        d.job.run()
        assert not d.job.error
        d.complete()
        report = json.loads(d.report())
        assert len(report["przebieg"]) == len(d.job.frames) > 0
        assert report["wyniki"]
    d.close()


def test_inspection_tools(window):
    import numpy as np
    from PySide6.QtCore import QPointF

    pytest.importorskip("moderngl")
    w = window
    w.draw()
    cad = w.cad
    assert cad.active, cad.error
    cad.ruler.setChecked(True)
    cad.heat.setChecked(True)
    w.draw()
    width, height = cad.r.fbo.size
    ids = np.frombuffer(cad.r.raw, np.uint8).reshape(height, width, 4)[::-1, :, 3]
    coords = np.argwhere(ids > 0)
    for y, x in (coords[5], coords[-5]):
        cad.select(QPointF((x + 0.5) * w.view.width() / width, (y + 0.5) * w.view.height() / height))
    w.draw()
    assert cad.active and len(cad.markers) == 2
    cad.section = (1.0, 0.0, 0.0, -50.0)
    w.draw()
    assert not cad.markers and cad.active
    cad.unclip()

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


def test_platform(window):
    from .vision_ui import Vision

    d = Vision(window)
    d.platform_demo()
    assert d.auto_map and len(d.tracks) == 3
    d.raw[:90] = 0
    d.analyze()
    assert not d.scene.isEnabled() and not d.tracks and not d.profile.corners
    d.platform_demo()
    assert d.scene.isEnabled()
    d.close()


def test_replan_from_latest_frame(window, monkeypatch):
    from time import monotonic
    from types import SimpleNamespace

    import cv2

    from .vision_ui import Vision
    from .watch import board_demo

    d = Vision(window)
    d.platform_demo()
    d.reference = list(d.tracks)
    image = board_demo()
    image[900:960, 350:410] = 225
    cv2.rectangle(image, (372, 904), (424, 956), (53, 65, 225), -1)
    d.camera = SimpleNamespace(error="", latest=(monotonic(), image))
    d.stamp = 0
    d.worker = SimpleNamespace(error="", result=([], False))
    d.lens_job = False
    calls = []
    monkeypatch.setattr(d, "plan", lambda: calls.append(d.replans))
    try:
        d.complete()
        assert calls == [1] and d.batch is None
        d.camera.latest = (monotonic(), image.copy())
        d.camera.latest[1][:95] = 0
        d.worker = SimpleNamespace(error="", result=([], False))
        d.complete()
        assert d.batch is None and not d.tracks
    finally:
        d.camera = None
        d.close()


def test_bench_offline(window, tmp_path, monkeypatch):
    from host.config import load_config

    from .bench import Bench, QFileDialog, QMessageBox

    d = Bench(window)
    assert d.session.port is None and not d.plus.isEnabled()
    d.fields[0].setValue(91)
    d.channel.setCurrentIndex(1)
    d.fields[0].setValue(76)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(tmp_path))
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    d.save_calibration()
    folder = next(tmp_path.glob("kalibracja-*"))
    assert load_config(folder / "config.yaml").rest_angles[:2] == [91, 76]
    assert (folder / "config.h").exists() and window.cfg.rest_angles[:2] == [90, 75]
    assert not any(d.report()["deklaracje"].values())
    d.close()


def test_public_show(window):
    from .festival import Festival
    from .vision import demo, identify

    before = window.snapshot()
    d = Festival(window)
    items, _ = identify(*demo(), False)
    row = (window.cfg.rest_angles, 1, items, 1)
    d.cache[0] = ([row, row], [1, 2])
    d.start(0)
    assert d.screen.original and d.timer.isActive()
    d.toggle()
    assert not d.timer.isActive()
    d.toggle()
    d.origin -= 5
    d.tick()
    assert d.count == 1 and d.delay.isActive()
    d.loop.setChecked(False)
    d.advance()
    assert d.worker is None
    d.failed("test")
    assert not d.cache
    d.reject()
    assert not d.delay.isActive() and before == window.snapshot()


def test_balance_window(window, app, tmp_path, monkeypatch):
    import json
    from time import monotonic, sleep

    from .balance_ui import Balance, QFileDialog

    d = Balance(window)
    d.compute()
    deadline = monotonic() + 45
    try:
        while d.worker and monotonic() < deadline:
            sleep(0.02)
            app.processEvents()
        assert len(d.rows) == 435, d.status.text()
        assert any(row["state"] == "w zakresie" for row in d.rows)
        d.inspect(6, 14)
        assert "X 200" in d.text.text()
        path = tmp_path / "report.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.export()
        assert len(json.loads(path.read_text(encoding="utf8"))["grid"]) == 435
        d.fields[0].setValue(0)
        assert not d.rows and not d.table.item(6, 14)
    finally:
        d.reject()


def test_dynamic_panel(window, app, monkeypatch, tmp_path):
    from time import monotonic, sleep

    from .dynamics_ui import Dynamics, QFileDialog

    d = Dynamics(window)
    assert not d.controls[0].isEnabled()
    d.reject()
    window.edit_rows([[140, *window.q[1:]], window.q.copy()])
    before = window.snapshot()
    d = Dynamics(window)
    d.show()
    d.inputs[1].setValue(0.5)
    d.compute()
    end = monotonic() + 10
    try:
        while d.job and monotonic() < end:
            sleep(0.01)
            app.processEvents()
        assert d.result is not None, d.head.text()
        d.toggle()
        assert d.scale > 1
        d.slider.setValue(0)
        assert not d.grab().isNull()
        path = tmp_path / "dynamics.csv"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.save()
        assert "inertia_kgf_cm_0" in path.read_text()
        d.inputs[0].setValue(50)
        assert d.result is None and not d.controls[3].isEnabled()
        assert window.snapshot() == before
    finally:
        d.reject()


def test_jenga_panel(window, app, monkeypatch, tmp_path):
    import json
    from time import monotonic, sleep

    from .jenga_ui import QFileDialog, Tower

    before = window.snapshot()
    d = Tower(window)
    d.inputs[0].setValue(1)
    d.show()
    d.compute()
    end = monotonic() + 30
    try:
        while d.job and monotonic() < end:
            sleep(0.02)
            app.processEvents()
        assert d.report and d.report["completed"] == 1, d.status.text()
        assert d.screen.original
        d.toggle()
        assert d.timer.isActive() and d.slider.value() == 0
        d.pause()
        d.jump(0)
        path = tmp_path / "tower.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        d.export()
        assert json.loads(path.read_text(encoding="utf8"))["completed"] == 1
        d.inputs[3].setValue(0)
        assert not d.frames and not d.play.isEnabled()
        assert window.snapshot() == before
    finally:
        d.reject()


def test_tower_camera_changed(window, monkeypatch):
    from time import monotonic
    from types import SimpleNamespace

    import cv2

    from .vision_ui import Vision

    d = Vision(window)
    d.mode.setCurrentIndex(1)
    d.platform_demo()
    assert len(d.tracks) == 9 and d.shape.isEnabled() and not d.sort.isEnabled()
    d.plan_mode = "tower"
    d.reference = list(d.tracks)
    image = d.raw.copy()
    image[1280:1350, 235:405] = 27
    cv2.rectangle(image, (265, 1285), (415, 1335), (136, 196, 234), -1)
    d.stamp = 0
    d.camera = SimpleNamespace(error="", latest=(monotonic(), image))
    d.worker = SimpleNamespace(error="", result=([], {}))
    d.lens_job = False
    calls = []
    monkeypatch.setattr(d, "plan", lambda: calls.append(d.replans))
    try:
        d.complete()
        assert calls == [1] and d.tower_result is None
        image[:100] = 0
        d.camera.latest = (monotonic(), image)
        d.worker = SimpleNamespace(error="", result=([], {}))
        d.complete()
        assert d.tower_result is None and not d.tracks
    finally:
        d.camera = None
        d.close()


def test_jenga_evidence(window, monkeypatch):
    from time import monotonic
    from types import SimpleNamespace

    import cv2

    from host.simulation.tower import slot

    from .vision_ui import QInputDialog, Vision

    d = Vision(window)
    d.mode.setCurrentIndex(1)
    d.platform_demo()
    d.camera = SimpleNamespace(latest=None, error="")
    d.stamp = monotonic()
    monkeypatch.setattr(QInputDialog, "getItem", lambda *_: ("1", True))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_: (2, True))

    def frame(image):
        d.camera.latest = (monotonic(), image)
        d.poll()

    try:
        d.observe()
        raw = d.raw.copy()
        for _ in range(3):
            frame(raw)
        assert d.recover.isEnabled()
        calls = []
        monkeypatch.setattr(d, "plan", lambda: calls.append(d.defer))
        d.recovery()
        assert calls == [1]
        hidden = raw.copy()
        hidden[250:800, 390:540] = 180
        frame(hidden)
        assert not d.tracks and not d.recover.isEnabled()
        moved = raw.copy()
        moved[1280:1350, 235:405] = 27
        goal = slot(1)
        rect = ((2 * (goal.x + 80), 2 * (365 - goal.y)), (150, 50), -goal.yaw)
        cv2.fillConvexPoly(moved, cv2.boxPoints(rect).astype("int32"), (136, 196, 234))
        for _ in range(3):
            frame(moved)
        assert d.evidence.state == "cel", d.monitor.text()
        assert not d.recover.isEnabled()
    finally:
        d.camera = None
        d.close()


def test_resume_preview(window):
    from .jenga_ui import Tower
    from .scattered import plan_scattered
    from .test_scattered import scene

    trials, r = plan_scattered(window.cfg, scene()[:1], resume="1 2 3 4 5 6 7 9", camera=(140, 0, 800))
    assert r["completed"] == 9 and r["planned"] == 1 and trials[0].position == 7
    d = Tower(window)
    try:
        d.preview(trials, r)
        assert len(d.frames[0][3]) == 8 and "8" in d.status.text()
    finally:
        d.reject()


def test_resume_dialog(window, monkeypatch):
    import cv2

    from host.simulation.tower import slot

    from .vision import identify
    from .vision_ui import QInputDialog, QMessageBox, Vision
    from .watch import locate

    d = Vision(window)
    try:
        d.mode.setCurrentIndex(1)
        d.platform_demo()
        assert d.resume_btn.isEnabled()
        image = d.raw.copy()
        image[1280:1350, 235:405] = 27
        goal = slot(1)
        rect = ((2 * (goal.x + 80), 2 * (365 - goal.y)), (150, 50), -goal.yaw)
        cv2.fillConvexPoly(image, cv2.boxPoints(rect).astype("int32"), (136, 196, 234))
        items, _ = identify(image, locate(image), True, wide=True)
        d.tracks = list(enumerate(items, 1))
        calls = []
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("auto", True))
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
        monkeypatch.setattr(d, "plan", lambda: calls.append(d.resume_fields))
        d.resume_tower()
        assert not calls
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
        d.resume_tower()
        assert calls == ["auto"] and len(d.reference) == 9
    finally:
        d.reject()


def test_measure_base(window):
    from host.simulation.tower import slot

    from .vision_ui import Vision

    d = Vision(window)
    try:
        d.mode.setCurrentIndex(1)
        d.platform_demo()
        d.tracks = [(1, slot(1).obstacle())]
        d.measure_base()
        assert "@" in d.anchor
        d.map_colors()
        assert not d.anchor
    finally:
        d.reject()



def test_light_theme_contrast_and_cpu_orbit(window):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPalette

    from .style import stylesheet

    window.theme(False)
    pal = QApplication.palette()
    assert pal.color(QPalette.WindowText).lightness() < 100
    assert pal.color(QPalette.Text).lightness() < 100
    assert pal.color(QPalette.Window).lightness() > 200
    css = stylesheet(False)
    assert "QLabel" in css and "#182638" in css

    window.cad.cpu.setChecked(True)
    window.cad.shutdown()
    az0 = window.view.az
    window.view.last = QPointF(10, 10)
    window.view.mouseMoveEvent(
        type("E", (), {"position": lambda self: QPointF(30, 10), "buttons": lambda self: Qt.LeftButton})()
    )
    assert window.view.az < az0

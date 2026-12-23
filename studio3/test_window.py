"""Główne okno: edycja, projekty, układ i widok 3D."""

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDockWidget

from .window import QApplication, Qt, Studio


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
    w2.layouts.reset()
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


def test_gap_switch(window, monkeypatch):
    pytest.importorskip("moderngl")
    pytest.importorskip("fcl")
    import sys

    window.enter()
    window.cad.gaps.setChecked(True)
    window.draw()
    assert window.cad.active and window.cad.r.gap.mm > 0
    monkeypatch.setitem(sys.modules, "fcl", None)
    window.draw()
    assert window.cad.active and not window.cad.gaps.isChecked() and window.cad.r.gap is None


@pytest.mark.parametrize("dark", [True, False])
def test_checkbox_is_visible(window, dark):
    """Ramka i zaznaczenie odróżniają się od tła, także w nieaktywnym polu."""
    import numpy as np
    from PySide6.QtWidgets import QCheckBox

    window.theme(dark)
    box = QCheckBox("", window.home)

    def look(checked, enabled):
        box.setChecked(checked)
        box.setEnabled(enabled)
        box.resize(24, 24)
        image = box.grab().toImage().convertToFormat(QImage.Format_RGB888)
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1)
        return rows[:, : image.width() * 3].reshape(image.height(), -1, 3).astype(int)

    for enabled in (True, False):
        empty, full = look(False, enabled), look(True, enabled)
        changed = np.abs(empty - empty[-1, -1]).max(axis=2) > 60
        assert changed.sum() > 20  # ramka
        assert (np.abs(full - empty).max(axis=2) > 60).sum() > 80  # wypełnienie


def test_load_map_fits_window(window, app):
    from .balance_ui import Balance

    d = Balance(window)
    d.show()
    d.resize(1060, 620)  # ekran testowy ma 800 px, więc okno otwiera się mniejsze
    app.processEvents()
    try:
        assert d.width() == 1060 and d.table.horizontalScrollBar().maximum() == 0
        last = d.table.columnViewportPosition(28) + d.table.columnWidth(28)
        assert last <= d.table.viewport().width()
    finally:
        d.reject()


def test_commit_is_visible(window, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from host.build_info import BuildInfo

    assert window.build.short in window.windowTitle()
    window.build = BuildInfo("b" * 40, True, "2026-12-23 10:00 UTC", "3.12.1", "Windows")
    monkeypatch.setattr(QMessageBox, "exec", lambda self: self.buttons()[0].click())
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: next(b for b in self.buttons() if b.text() == "Kopiuj"))
    window.commands["app.about"].trigger()
    text = QApplication.clipboard().text()
    assert "b" * 40 in text and "Zbudowano 2026-12-23" in text

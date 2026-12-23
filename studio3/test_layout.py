"""Układy paneli, monitory, skala, kontrast, obrót widoków i reset."""

import re

import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtWidgets import QDockWidget, QFormLayout, QLabel, QScrollArea, QSpinBox, QVBoxLayout

from host.config import load_config
from host.simulation import camera
from tools import ui_check

from .layout import KEYS, PRESETS
from .screens import Dialog, areas, fit, nearest
from .style import alarm, contrast, stylesheet
from .window import Studio

LEFT, RIGHT = QRect(0, 0, 1920, 1040), QRect(1920, 0, 1366, 728)


def visible(w):
    return {d.objectName() for d in w.findChildren(QDockWidget) if d.isVisible()}


# Układy dla zadań


@pytest.mark.parametrize("name", PRESETS)
def test_preset(window, app, name):
    before = window.snapshot()
    window.commands[f"layout.{name}"].trigger()
    app.processEvents()
    assert visible(window) == set(PRESETS[name]) and window.bar.isVisible()
    assert window.snapshot() == before


def test_own_layout(window, app):
    window.layouts.apply("Edycja sekwencji")
    window.addDockWidget(Qt.LeftDockWidgetArea, window.findChild(QDockWidget, "Sekwencja"))
    window.layouts.write("  Lekcja 1 ")
    window.layouts.apply("Wszystkie panele")
    window.layouts.load("Lekcja 1")
    app.processEvents()
    assert visible(window) == {"Sekwencja"}
    assert window.dockWidgetArea(window.findChild(QDockWidget, "Sekwencja")) == Qt.LeftDockWidgetArea
    assert [a.text() for a in window.layouts.items] == ["Lekcja 1"]
    for bad in ("", "a/b", "a\\b", "x" * 41, "Podgląd 3D"):
        with pytest.raises(ValueError):
            window.layouts.write(bad)
    window.settings.setValue("layouts/Uszkodzony", "tekst")
    with pytest.raises(ValueError, match="Uszkodzony"):
        window.layouts.load("Uszkodzony")


# Położenie okien


@pytest.mark.parametrize(
    "rect",
    [
        (2500, 300, 900, 600),  # monitor odłączony
        (-3000, -900, 900, 600),
        (100, -200, 900, 600),  # pasek tytułu nad ekranem
        (1890, 200, 900, 600),  # wystaje tylko 30 px
        (0, 32, 2500, 1500),  # większe niż ekran
    ],
)
def test_lost_window_returns(rect):
    new = fit(QRect(*rect), [LEFT])
    assert LEFT.contains(new.adjusted(0, -32, 0, 0))
    assert new.size() == QRect(*rect).size().boundedTo(new.size())
    assert fit(new, [LEFT]) == new


def test_reachable_window_stays():
    for rect in [QRect(1500, 300, 900, 600), QRect(1600, 40, 700, 500), QRect(-300, 100, 900, 600)]:
        assert fit(rect, [LEFT, RIGHT]) == rect
    assert LEFT.contains(fit(QRect(-300, 100, 900, 600), [LEFT], strict=True))
    assert nearest(QRect(2000, 0, 100, 100), [LEFT, RIGHT]) == RIGHT
    assert nearest(QRect(9000, 0, 100, 100), [LEFT, RIGHT]) == RIGHT


def test_saved_position_off_screen(window, app):
    window.setGeometry(5000, 4000, 700, 500)
    window.layouts.note()
    window.layouts.store()
    other = Studio(window.settings)
    other.show()
    app.processEvents()
    assert areas()[0].contains(other.geometry())
    other.close()


def test_floating_panel_returns(window, app):
    d = window.findChild(QDockWidget, "Osie")
    d.setFloating(True)
    d.move(9000, 9000)
    window.layouts.rescue()
    assert areas()[0].contains(d.geometry())


def test_damaged_settings_are_ignored(window, app):
    for key in ("geometry", "layout", "monitors/order"):
        window.settings.setValue(key, "zły wpis")
    window.settings.setValue(window.layouts.slot(window.layouts.key) + "/layout", 5)
    other = Studio(window.settings)
    other.enter()
    assert visible(other) == set() or not other.isVisible()
    other.close()


# Zestawy monitorów w osobnym procesie, bo wtyczka czyta je przy starcie

SESSION = """
import os, sys
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QDockWidget
from studio3.window import Studio
app = QApplication([]); app.setStyle("Fusion")
w = Studio(QSettings(sys.argv[1], QSettings.IniFormat)); w.show(); w.enter(); app.processEvents()
g = w.geometry()
d = w.findChild(QDockWidget, "Osie")
print("STAN", g.x(), g.y(), g.width(), g.height(), w.dockWidgetArea(d).value, len(app.screens()), flush=True)
if len(sys.argv) > 2:
    w.setGeometry(*map(int, sys.argv[2:6]))
    w.addDockWidget(Qt.DockWidgetArea(int(sys.argv[6])), d)
app.processEvents(); w.cad.cpu.setChecked(True); w.close(); w.settings.sync(); os._exit(0)
"""


def session(tmp_path, screens, *change):
    done = ui_check.launch(tmp_path, screens, "-c", SESSION, str(tmp_path / "s.ini"), *map(str, change))
    rows = [r for r in done.stdout.splitlines() if r.startswith("STAN")]
    assert rows, done.stderr
    return list(map(int, rows[0].split()[1:]))


def test_layout_belongs_to_monitors(tmp_path):
    laptop = [("laptop", 0, 0, 1366, 720, 1)]
    desk = [*laptop, ("biurko", 1366, 0, 1920, 1040, 1)]
    left, right = Qt.LeftDockWidgetArea.value, Qt.RightDockWidgetArea.value
    session(tmp_path, laptop, 40, 60, 800, 500, left)
    session(tmp_path, desk, 1500, 100, 1500, 800, right)
    assert session(tmp_path, desk)[:5] == [1500, 100, 1500, 800, right]
    assert session(tmp_path, laptop)[:5] == [40, 60, 800, 500, left]
    # Nieznany zestaw dostaje ostatni układ, przesunięty na ekran.
    session(tmp_path, desk)
    x, y, w, h, area, _ = session(tmp_path, [("mały", 0, 0, 1024, 560, 1.25)])
    assert x >= 0 and y >= 0 and x + w <= 1024 and y + h <= 560 and area == right


@pytest.mark.parametrize("screen", ["1366x768@125", "1920x1080@200"])
def test_windows_fit_small_screen(tmp_path, screen):
    assert ui_check.run(tmp_path, screen) == []


def test_bad_screen():
    for text in ("1366x768", "1366x768@90", "0x0@100"):
        with pytest.raises(ValueError):
            ui_check.read(text)


def test_tall_dialog_scrolls(window, app):
    d = Dialog(window)
    box = QVBoxLayout(d)
    form = QFormLayout()
    box.addLayout(form)
    for i in range(60):
        form.addRow(f"Pole {i}", QSpinBox())
    stop = QLabel("STOP")
    box.addWidget(stop)
    d.pinned = [stop]
    d.show()
    app.processEvents()
    area = d.findChild(QScrollArea, "overflow")
    assert areas()[0].contains(d.geometry()) and area.verticalScrollBar().maximum() > 0
    assert stop.parent() is d and stop.geometry().top() >= area.geometry().bottom()
    d.close()
    d.show()
    assert len(d.findChildren(QScrollArea)) == 1
    d.close()


def test_stop_is_never_scrolled(window):
    from .bench import Bench
    from .screens import scrollable

    d = Bench(window)
    scrollable(d, d.pinned)
    assert d.pinned == [d.stop_btn] and d.stop_btn.parent() is d
    d.close()
    assert "Stop" in window.console.pinned[0].text()


# Reset


def test_reset_keeps_robot_settings(window, app):
    s = window.settings
    window.layouts.write("Mój")
    window.console.users.setCurrentText("Domyślny")
    s.setValue("operator", "Domyślny")
    s.setValue("tool/test", "x")
    window.layouts.store()
    window.addDockWidget(Qt.BottomDockWidgetArea, window.findChild(QDockWidget, "Osie"))
    window.edit_rows([window.q.copy()])
    layout = re.compile("|".join(f"{k}(/|$)" for k in KEYS))
    keep = {k: s.value(k) for k in s.allKeys() if not layout.match(k)}
    project, cfg, history = window.snapshot(), window.cfg, window.history.count()
    window.commands["layout.reset"].trigger()
    app.processEvents()
    assert visible(window) == {"Osie", "Sekwencja"}
    assert window.dockWidgetArea(window.findChild(QDockWidget, "Osie")) == Qt.LeftDockWidgetArea
    assert not [k for k in s.allKeys() if layout.match(k)]
    assert {k: s.value(k) for k in s.allKeys()} == keep
    assert window.snapshot() == project and window.cfg is cfg and window.history.count() == history
    assert window.layouts.names() == ["Mój"]


# Kontrast


def rules(dark):
    """Pary kolorów z arkusza: selektor, tekst, tło, ramka."""
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", stylesheet(dark)):
        found = {k.strip(): v for k, _, v in (row.partition(":") for row in body.split(";"))}
        yield selectors.strip(), found


def test_contrast_formula():
    assert contrast("#ffffff", "#000000") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("dark", [True, False])
def test_theme_contrast(dark):
    full = dict(white="#ffffff")
    sheet = list(rules(dark))
    base = next(b for s, b in sheet if s.startswith("QMainWindow"))["background"]
    card = next(b for s, b in sheet if s.startswith("QToolBar,"))["background"]
    checked = 0
    for selector, body in sheet:
        color = full.get(body.get("color"), body.get("color"))
        back = body.get("background")
        if color:
            for ground in [back] if back and back.startswith("#") else [base, card]:
                assert contrast(color, ground) >= 4.5, (selector, color, ground)
                checked += 1
        if ("QLineEdit" in selector or "QPushButton" in selector) and "border" in body and "#primary" not in selector:
            edge = re.search("#[0-9a-f]{6}", body["border"])[0]
            assert min(contrast(edge, base), contrast(edge, card)) >= 3, selector
            checked += 1
    assert checked > 25
    assert contrast(alarm(dark), card) >= 4.5


@pytest.mark.parametrize("dark", [True, False])
def test_palette_contrast(window, app, dark):
    from PySide6.QtGui import QPalette

    window.theme(dark)
    p = app.palette()
    for text, ground in [
        ("WindowText", "Window"), ("Text", "Base"), ("Text", "AlternateBase"), ("ButtonText", "Button"),
        ("PlaceholderText", "Base"), ("ToolTipText", "ToolTipBase"), ("HighlightedText", "Highlight"),
    ]:  # fmt: skip
        assert contrast(*(p.color(getattr(QPalette, r)).name() for r in (text, ground))) >= 4.5, text


def test_block_text_is_white(window, app):
    """Styl listy nie może nadpisać koloru tekstu na kolorowych blokach."""
    window.theme(False)
    window.open_console()
    app.processEvents()
    blocks = window.console.blocks
    blocks.setCurrentRow(-1)
    image = blocks.viewport().grab(blocks.visualItemRect(blocks.item(0))).toImage()
    ground = image.pixelColor(image.width() - 5, image.height() // 2).name()
    best = max(
        contrast(image.pixelColor(x, y).name(), ground) for x in range(140) for y in range(image.height())
    )
    assert image.pixelColor(2, 2).lightness() < 128 and best > 4.5
    window.console.close()


# Obrót


@pytest.mark.parametrize("az,el", [(0, 0), (-58, 24), (130, -35), (-90, 90), (400, 60)])
def test_basis_is_right_handed(az, el):
    b = camera.basis(az, el)
    np.testing.assert_allclose(b @ b.T, np.eye(3), atol=1e-12)
    assert np.linalg.det(b) == pytest.approx(1)
    assert b[2, 2] == pytest.approx(np.sin(np.radians(el))) and b[0, 2] == 0  # poziom zostaje poziomy


def test_views_match_axis_names():
    assert camera.basis(*camera.VIEWS["Przód"][:2])[2] @ [0, -1, 0] == pytest.approx(1)
    assert camera.basis(*camera.VIEWS["Bok"][:2])[2] @ [1, 0, 0] == pytest.approx(1)
    assert camera.basis(*camera.VIEWS["Góra"][:2])[2] @ [0, 0, 1] == pytest.approx(1)


def spot(image, color):
    """Środek pikseli bliskich kolorowi BGR."""
    y, x = np.nonzero(np.abs(image.astype(int) - color).max(axis=2) < 12)
    return np.array([x.mean(), y.mean()])


def test_schematic_is_seen_from_above():
    """Przy widoku z góry bliższa część osi Y leży na obrazie niżej, tak samo w STL i na schemacie."""
    from host.simulation.scene import render

    cfg = load_config()
    image = render(cfg.rest_angles, cfg, 70, 40)
    b = camera.basis(70 - camera.SCREEN, 40)

    def place(p):
        return np.array([430, 320]) + 0.83 * np.array([1, -1]) * (b[:2] @ (np.array(p) - [0, 0, 110]))

    for color, axis in [((95, 110, 255), [1, 0, 0]), ((140, 215, 85), [0, 1, 0])]:
        seen, start, end = spot(image, color), place([0, 0, 0]), place(np.array(axis) * 90)
        assert np.dot(seen - start, end - start) > 0
        assert (seen[1] > start[1]) == (b[2] @ axis > 0)  # bliżej kamery znaczy niżej na obrazie


def test_same_direction_in_both_engines(window):
    pytest.importorskip("moderngl")
    window.draw()
    if not window.cad.active:
        pytest.skip(window.cad.error)

    def drag(x, y):
        window.view.last = QPointF(0, 0)
        window.view.mouseMoveEvent(
            type("E", (), {"position": lambda _: QPointF(x, y), "buttons": lambda _: Qt.LeftButton})()
        )

    def directions():
        c = window.cad.r.camera
        return (c.az + camera.SCREEN, c.el), (window.view.az, window.view.el)

    drag(50, 20)
    gl, cpu = directions()
    assert gl == pytest.approx(cpu)
    window.cad.cpu.setChecked(True)
    window.draw()
    drag(-30, 10)
    turned = window.view.az, window.view.el
    assert turned == pytest.approx((cpu[0] + 30 * camera.SPEED, cpu[1] + 10 * camera.SPEED))
    window.commands["camera.Bok"].trigger()
    assert (window.view.az, window.view.el) == (90, 0)
    window.cad.cpu.setChecked(False)
    window.draw()
    gl, cpu = directions()
    assert gl == pytest.approx(cpu) and window.cad.r.camera.ortho

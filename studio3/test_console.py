"""Bloki, profile sterowania i odczyt pada."""

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtTest import QTest

from .window import QSettings, Qt, Studio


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


BAD_PROFILES = [
    "[[0.1, 0.9",
    "",
    "null",
    '{"base_x": [0, 1]}',
    "[[0, 1]]",
    "[[0, 1], [0, 1], [0, 1], [0, 1], 5]",
    "[[0, 1, 2], [0, 1], [0, 1], [0, 1], [0, 1]]",
    '[["0", "1"], [0, 1], [0, 1], [0, 1], [0, 1]]',
    "[[false, true], [0, 1], [0, 1], [0, 1], [0, 1]]",
    "[[0, NaN], [0, 1], [0, 1], [0, 1], [0, 1]]",
    "[[0, 1e999], [0, 1], [0, 1], [0, 1], [0, 1]]",
    "[[1, 0], [0, 1], [0, 1], [0, 1], [0, 1]]",
    "[" * 100000,
]


@pytest.mark.parametrize("raw", BAD_PROFILES, ids=range(len(BAD_PROFILES)))
def test_damaged_profile_validation(raw):
    from host.config import load_config

    from .control import read_profile

    with pytest.raises(ValueError):
        read_profile(load_config(), raw)


@pytest.mark.parametrize("raw", ["[[0.1, 0.9", ["[[0.1", "0.9]]"]], ids=["json", "lista INI"])
def test_damaged_profile_at_start(tmp_path, app, raw):
    path = str(tmp_path / "prefs.ini")
    prefs = QSettings(path, QSettings.IniFormat)
    prefs.setValue("gestures/Domyślny", raw)
    prefs.setValue("delay", 520)
    prefs.sync()
    w = Studio(QSettings(path, QSettings.IniFormat))
    try:
        assert w.gesture_cfg == w.cfg and w.delay == 520
        assert "uszkodzony" in w.console.status.text()
        saved = QSettings(path, QSettings.IniFormat)
        assert saved.value("gestures-damaged/Domyślny/1") == raw
        assert not saved.contains("gestures/Domyślny")
        w.console.select()
        assert not w.settings.contains("gestures-damaged/Domyślny/2")
        w.settings.setValue("gestures/Domyślny", "null")
        w.console.select()
        assert w.settings.value("gestures-damaged/Domyślny/1") == raw
        assert w.settings.value("gestures-damaged/Domyślny/2") == "null"
    finally:
        w.close()


def test_damaged_profile_keeps_others(window):
    c = window.console
    c.users.setCurrentText("Test")
    c.boxes[0].setValue(0.22)
    c.apply()
    good = window.settings.value("gestures/Test")
    window.settings.setValue("gestures/Domyślny", "[[0, 1]]")
    c.users.setCurrentText("Domyślny")
    c.select()
    assert window.gesture_cfg == window.cfg
    assert window.settings.value("gestures/Test") == good
    c.users.setCurrentText("Test")
    c.select()
    assert window.gesture_cfg.mapping.base_x.src[0] == 0.22


def test_damaged_profile_without_backup(window, monkeypatch):
    """The original must survive when the settings store rejects the copy."""
    w = window
    w.settings.setValue("gestures/Domyślny", "null")
    monkeypatch.setattr(QSettings, "status", lambda self: QSettings.AccessError)
    w.console.select()
    assert w.gesture_cfg == w.cfg
    assert w.settings.value("gestures/Domyślny") == "null"


@pytest.mark.parametrize(
    "raw",
    [
        "[[",
        "null",
        "5",
        "[[], {}, 1]",
        '[[["Nieznany", ""]], {}]',
        '[[["Czekaj", 400]], {}]',
        "[[], 7]",
        '[[], {"Ruch 1": []}]',
        '[[], {"Ruch 1": [[90, 90]]}]',
        '[[], {"Ruch 1": [[NaN, 75, 110, 90, 90, 90]]}]',
        '[[], {"Ruch 1": [["90", 75, 110, 90, 90, 90]]}]',
    ],
)
def test_damaged_lesson_at_start(tmp_path, app, raw):
    from .control import LESSON

    path = str(tmp_path / "prefs.ini")
    prefs = QSettings(path, QSettings.IniFormat)
    prefs.setValue("lesson", raw)
    prefs.sync()
    w = Studio(QSettings(path, QSettings.IniFormat))
    try:
        assert [list(row) for row in w.console.rows()] == LESSON and not w.console.clips
        assert "program" in w.console.status.text()
        saved = QSettings(path, QSettings.IniFormat)
        assert saved.value("lesson-damaged/1") == raw and not saved.contains("lesson")
    finally:
        w.close()


def test_old_lesson_format(window):
    q = list(window.cfg.rest_angles)
    window.settings.setValue("lesson", f'[[["Nagranie", ""]], [{q}]]')
    window.console.load()
    assert window.console.clips == {"Ruch 1": [q]}
    assert window.console.rows() == [("Nagranie", "Ruch 1")]


def test_controller_axes():
    from .control import axes

    class Device:
        def get_axis(self, i):
            return [16384, -16384, 0, 0, 0, 16384][i]

        def get_button(self, i):
            return i == 9

    assert axes(Device()) == [0.5, 0.5, 0, 0, -1, 0.5]

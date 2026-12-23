"""Wspólne okno Studio dla testów Qt."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def app():
    widgets = pytest.importorskip("PySide6.QtWidgets")
    a = widgets.QApplication.instance() or widgets.QApplication([])
    a.setStyle("Fusion")
    return a


@pytest.fixture
def window(tmp_path, app):
    from .window import QSettings, Studio

    w = Studio(QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat))
    w.resize(1024, 600)
    w.show()
    w.enter()
    app.processEvents()
    yield w
    w.console.halt()
    w.saved = w.snapshot()
    w.close()

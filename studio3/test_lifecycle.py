"""Rejestr akcji, wspólny wynik, zapis plików i zamykanie zadań."""

import json

import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QMessageBox

from . import export
from .codes import Code
from .fakes import until
from .faults import Fault
from .results import PlanKind, PlanStatus, motion, sorting, timed, tower
from .tasks import Worker, running, stop_all


def test_every_menu_item_is_registered(window):
    items = window.commands.items
    known = set(items.values()) | set(window.panels.actions())  # panele tworzą własne przełączniki Qt
    todo = list(window.menuBar().actions())
    while todo:
        action = todo.pop()
        if action.menu():
            todo += action.menu().actions()
        elif not action.isSeparator():
            assert action in known, action.text()
    keys = [a.shortcut().toString() for a in items.values() if not a.shortcut().isEmpty()]
    assert len(keys) == len(set(keys)) and all(items[name].objectName() == name for name in items)


def test_menu_and_toolbar_share_actions(window):
    c = window.commands
    for name in ("project.save", "app.stop", "edit.undo"):
        assert c[name] in window.actions.actions() and c[name] in window.bar.actions()
    assert c["scene.load"] in c.menu("Ruch").actions() and c["scene.load"] in c.menu("Symulacja R2").actions()
    with pytest.raises(ValueError):
        c.add("app.stop", "Inny", None)
    with pytest.raises(ValueError):
        c.add("inny", "Inny", None, key="Esc")
    assert "inny" not in c.items


def test_action_error_reaches_status_bar(window):
    def broken():
        raise ValueError("opis błędu")

    window.commands.add("test.broken", "Błąd", broken).trigger()
    assert "opis błędu" in window.statusBar().currentMessage()


def test_bad_scene_file_keeps_objects(window, tmp_path, monkeypatch):
    from .offline import QFileDialog

    path = tmp_path / "zla.json"
    path.write_text("{", encoding="utf-8")
    window.objects = before = ["bieżąca scena"]
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
    window.commands["scene.load"].trigger()
    assert window.objects is before and window.statusBar().currentMessage()
    window.objects = []


def test_results_have_one_format():
    whole = tower([1, 2], dict(count=2, completed=2))
    part = tower([1], dict(count=3, completed=1))
    assert whole.status is PlanStatus.COMPLETE and part.status is PlanStatus.PARTIAL and part.missing == 2
    line = timed(PlanKind.MOTION, lambda: motion("line", "trasa"))
    assert line.ok and line.data == "trasa" and line.seconds >= 0

    def stop():
        raise InterruptedError

    def fail():
        raise Fault(Code.FIELDS_NONE)

    cancelled, bad = timed(PlanKind.TOWER, stop), timed(PlanKind.MAP, fail)
    assert cancelled.status is PlanStatus.CANCELLED and not cancelled.ok
    assert bad.status is PlanStatus.FAILED and str(bad.error) == "Brak rozpoznanych pól podstawy."
    rows = [r.summary() for r in (whole, part, line, cancelled, bad, sorting([[]], True))]
    assert len({tuple(r) for r in rows}) == 1 and json.dumps(rows)
    assert rows[1]["status"] == "częściowy" and rows[4]["error"] == "FIELDS_NONE"


def folder(path):
    return sorted(p.name for p in path.iterdir())


def test_cancelled_export_keeps_old_file(tmp_path):
    path = tmp_path / "ruch.csv"
    path.write_text("poprzednia wersja", encoding="utf-8")
    sent = []

    def chunks():
        for i in range(10):
            sent.append(i)
            yield b"x" * 100_000

    with pytest.raises(export.Cancelled):
        export.write(path, chunks(), lambda: len(sent) > 4)
    assert path.read_text(encoding="utf-8") == "poprzednia wersja" and folder(tmp_path) == ["ruch.csv"]
    assert len(sent) == 5

    def broken():
        yield b"poczatek"
        raise ValueError("błąd danych")

    with pytest.raises(ValueError, match="błąd danych"):
        export.write(path, broken())
    with pytest.raises(export.Cancelled):
        export.write(tmp_path / "nowy.csv", [b"x"], lambda: True)
    assert path.read_text(encoding="utf-8") == "poprzednia wersja" and folder(tmp_path) == ["ruch.csv"]
    export.write(path, [b"a", b"b"])
    assert path.read_bytes() == b"ab" and folder(tmp_path) == ["ruch.csv"]
    with pytest.raises(OSError):
        export.write(tmp_path / "brak" / "a.csv", [b"x"])


def test_csv_matches_numpy(tmp_path):
    table = np.random.default_rng(3).normal(size=(1203, 5)) * 1e3
    np.savetxt(tmp_path / "a", table, delimiter=";", fmt="%.6f", header="a;b", comments="", newline="\n")
    export.write(tmp_path / "b", export.table_chunks("a;b", table))
    assert (tmp_path / "a").read_text().split() == (tmp_path / "b").read_text().split()


@pytest.mark.parametrize("stop_at", [None, 2])
def test_export_dialog(window, tmp_path, monkeypatch, stop_at):
    path = tmp_path / "a.csv"
    path.write_bytes(b"stary")
    shown = []

    class Dialog(export.QProgressDialog):
        def setValue(self, value):
            shown.append(value)
            super().setValue(value)
            if value == stop_at:
                self.cancel()

    monkeypatch.setattr(export, "QProgressDialog", Dialog)
    args = (window, path, [b"1", b"2", b"3"], 3)
    if stop_at is None:
        export.write_with_progress(*args)
        assert path.read_bytes() == b"123" and shown == [1, 2, 3]
    else:
        with pytest.raises(export.Cancelled):
            export.write_with_progress(*args)
        assert path.read_bytes() == b"stary" and folder(tmp_path) == ["a.csv", "prefs.ini"]


def test_png_export(window, tmp_path, monkeypatch):
    path = tmp_path / "model.png"
    monkeypatch.setattr("studio3.window.QFileDialog.getSaveFileName", lambda *_: (str(path), ""))
    window.png()
    assert path.read_bytes().startswith(b"\x89PNG") and folder(tmp_path) == ["model.png", "prefs.ini"]


def endless(cancel):
    from time import sleep

    while not cancel():
        sleep(0.001)
    raise InterruptedError("Anulowano")


def test_stop_all_waits_for_every_task(app):
    tasks = [Worker(endless) for _ in range(3)]
    for t in tasks:
        t.start()
    until(lambda: len(running()) >= 3)
    stop_all()
    assert not running() and all(t.error == "Anulowano" for t in tasks)


@pytest.mark.parametrize("name", ["balance", "tower", "dynamics", "show", "motion", "vision"])
def test_closing_studio_stops_open_window(app, tmp_path, monkeypatch, name):
    """Zamknięcie głównego okna w trakcie obliczeń nie zostawia wątku."""
    from . import source
    from .fakes import FakeCapture
    from .vision import demo
    from .window import QSettings, Studio

    w = Studio(QSettings(str(tmp_path / "p.ini"), QSettings.IniFormat))
    w.show()
    w.enter()
    if name == "balance":
        from .balance_ui import Balance

        d = Balance(w)
        d.compute()
    elif name == "tower":
        from .jenga_ui import Tower

        d = Tower(w)
        d.compute()
    elif name == "dynamics":
        from .dynamics_ui import Dynamics

        w.edit_rows([[90, 90, 90, 90, 90, 90], [60, 90, 90, 90, 90, 90]] * 20)
        w.saved = w.snapshot()
        d = Dynamics(w)
        d.compute()
    elif name == "show":
        from .festival import Festival

        d = Festival(w)
        d.start(0)
    elif name == "motion":
        from .motion import Setup

        d = Setup(w, 5)
        d.launch()
    else:
        from .vision_ui import Vision

        monkeypatch.setattr(source, "_open_camera", lambda *_: FakeCapture(demo()[0]))
        d = Vision(w)
        d.show()
        d.toggle()
        thread = d.camera._thread
        d.session.work(lambda cancel, _: endless(cancel), True)
        jobs = d.session.jobs._thread
        until(lambda: thread.is_alive() and jobs.is_alive())
    if name != "vision":
        assert running()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Discard)
    assert w.close()
    assert not running() and not w.refresh.isActive() and not w.timer.isActive()
    if name == "vision":
        assert not thread.is_alive() and not jobs.is_alive()
    app.processEvents()


def test_dynamics_can_be_cancelled(window):
    from .dynamics import study

    rows = [[90] * 6, [60, 90, 90, 90, 90, 90]]
    with pytest.raises(InterruptedError):
        study(window.cfg, rows[0], rows, [1, 1], cancel=lambda: True)


def test_late_refresh_does_not_create_context(window):
    pytest.importorskip("moderngl")
    window.draw()
    assert window.cad.active
    renderer = window.cad.r
    window.cad.close()
    window.draw()
    assert renderer.closed and window.cad.r is None and not window.cad.active

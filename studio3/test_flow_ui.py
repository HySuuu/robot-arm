"""Edytor graficzny programu: bloki, połączenia, formularz, historia i zapis w projekcie."""

import json

import pytest

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from .blocks import compile_blocks
from .flow import ANGLE, MAIN, Program, loads, to_data
from .projects import decode
from .test_flow import LESSON, branch, with_function


@pytest.fixture
def editor(window, app):
    window.flow.open()
    app.processEvents()
    return window.flow.editor


def ops(editor):
    return [(b.id, b.op, b.next, b.other) for b in editor.function.blocks.values()]


def wait_for_end(window, app):
    path = []
    while window.timer.isActive():
        window.timer.stop()
        window.step()
        path.append(window.q)
    return path


def test_build_and_run(window, app, editor):
    assert not editor.start.isEnabled()
    editor.add("Powtórz")
    editor.add("Oś")  # trafia do środka pętli
    editor.fields["angle"].setText("110°")
    editor.fields["angle"].editingFinished.emit()
    assert ops(editor) == [(1, "Start", 2, None), (2, "Powtórz", None, 3), (3, "Oś", 2, None)]
    assert editor.start.isEnabled() and editor.problems.item(0).text() == "Brak błędów"
    editor.start.click()
    assert window.timer.isActive(), editor.status.text()
    assert "instrukcje: 8" in editor.status.text()
    assert wait_for_end(window, app)[-1][0] == 110


def test_escape_stops(window, editor):
    editor.add("Czekaj")
    editor.start.click()
    assert window.timer.isActive()
    QTest.keyClick(editor, Qt.Key_Escape)
    assert not window.timer.isActive()
    editor.start.click()
    editor.hide()
    assert not window.timer.isActive()


def test_error_disables_start_and_points_to_block(editor):
    editor.add("Czekaj")
    editor.fields["time"].setText("500 mm")
    editor.fields["time"].editingFinished.emit()
    assert not editor.start.isEnabled()
    assert "wielkość to czas, a podano: długość" in editor.problems.item(0).text()
    editor.select()
    editor.reveal(editor.problems.item(0))
    assert editor.selected() == [2]
    editor.run()  # skrót nie omija blokady
    assert not editor.w.timer.isActive()


def test_undo_and_redo(window, editor):
    empty = window.snapshot()
    editor.add("Otwórz")
    editor.add("Zamknij")
    editor.select(2)
    QTest.keyClick(editor.canvas, Qt.Key_Delete)
    assert ops(editor) == [(1, "Start", 3, None), (3, "Zamknij", None, None)]
    window.flow.history.undo()
    assert len(editor.function.blocks) == 3
    for _ in range(2):
        window.flow.history.undo()
    assert window.snapshot() == empty and "flow" not in json.loads(empty)
    window.flow.history.redo()
    assert ops(editor)[1][1] == "Otwórz"
    editor.select(1)
    editor.remove()
    assert "nie można usunąć" in editor.status.text()


def test_mouse_connects_and_moves(app, editor):
    editor.change(lambda: setattr(editor.flow, "program", branch()))
    editor.change(lambda: editor.function.arrange())
    editor.canvas.whole()
    app.processEvents()
    view, items = editor.canvas, editor.diagram.items_by_id

    def drag(a, b):
        points = [view.mapFromScene(p) for p in (a, b)]
        QTest.mousePress(view.viewport(), Qt.LeftButton, Qt.NoModifier, points[0])
        QTest.mouseMove(view.viewport(), (points[0] + points[1]) / 2)
        QTest.mouseMove(view.viewport(), points[1])
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, Qt.NoModifier, points[1])

    middle = items[5].pos() + QPoint(95, 28)
    drag(items[4].port("next"), middle)
    assert editor.function.blocks[4].next == 5
    items = editor.diagram.items_by_id
    drag(items[3].port("other"), items[3].pos() + QPoint(260, -60))
    assert editor.function.blocks[3].other is None
    items = editor.diagram.items_by_id
    drag(items[2].port("next"), items[1].pos() + QPoint(95, 28))
    assert editor.function.blocks[2].next == 3 and "Start" in editor.status.text()
    items = editor.diagram.items_by_id
    x, count = editor.function.blocks[5].x, editor.flow.history.count()
    start = items[5].pos() + QPoint(40, 28)
    drag(start, start + QPoint(60, 0))
    assert editor.function.blocks[5].x == pytest.approx(x + 60, abs=6)
    assert editor.flow.history.count() == count + 1


def test_functions_and_parameters(monkeypatch, editor):
    from . import flow_ui

    monkeypatch.setattr(flow_ui.QInputDialog, "getText", lambda *a, **k: ("Obrót", True))
    editor.new_function()
    assert editor.name == "Obrót"
    editor.param_name.setText("kat")
    editor.param_type.setCurrentText(ANGLE)
    editor.add_param()
    editor.add("Oś")
    editor.fields["angle"].setText("kat")
    editor.commit()
    editor.select_function(MAIN)
    editor.add("Wywołaj")
    assert editor.function.blocks[2].args == {"call": "Obrót", "kat": "0°"}
    editor.fields["kat"].setText("45°")
    editor.commit()
    editor.select_function("Obrót")
    editor.params.setCurrentRow(0)
    editor.drop_param()
    assert editor.flow.program.functions[MAIN].blocks[2].args == {"call": "Obrót"}
    assert not editor.start.isEnabled()
    editor.flow.history.undo()
    assert editor.start.isEnabled()
    editor.new_function()
    assert "zajęta" in editor.status.text()
    editor.drop_function()
    assert editor.name == MAIN and "nie ma podprogramu" in editor.problems.item(0).text()


def test_sensor_table_selects_branch(window, app, editor):
    editor.change(lambda: setattr(editor.flow, "program", branch()))
    editor.run()
    assert "nie ma jeszcze odczytu" in editor.status.text() and editor.selected() == [3]
    editor.add_reading()
    editor.table.item(0, 2).setText("abc")
    assert "muszą być liczbami" in editor.status.text() and editor.flow.sensors.tracks == {"nacisk": [(0, 0)]}
    editor.run()
    assert wait_for_end(window, app)[-1][0] == 120
    editor.table.item(0, 2).setText("400")
    before = window.q.copy()
    editor.run()
    after = wait_for_end(window, app)[-1]
    assert after[:-1] == before[:-1] and after[-1] != before[-1]  # tylko szczęki
    editor.drop_reading()  # bez zaznaczonego wiersza nic nie robi
    editor.table.setCurrentCell(0, 0)
    editor.drop_reading()
    assert editor.flow.sensors.tracks == {}


def test_list_becomes_diagram(window, editor):
    window.console.restore([list(row) for row in LESSON], {})
    editor.take_rows()
    old = compile_blocks(window.cfg, window.q, LESSON, {})
    played = []
    window.play = lambda frames, _: played.extend(frames) or 1.0
    editor.run()
    assert played == old


def test_project_keeps_program(tmp_path, window, editor):
    window.confirm = lambda: True
    program = with_function(calls=[dict(kat="60°", postoj="80 ms")])
    editor.change(lambda: setattr(editor.flow, "program", program))
    editor.add_reading()
    path = tmp_path / "a.robotarm"
    window.write(str(path))
    data = decode(path, window.cfg, window.delay)
    assert data["flow"]["program"] == to_data(program)
    window.projects.new()
    assert window.flow.program.empty and len(editor.function.blocks) == 1
    assert not window.flow.history.canUndo()
    window.load(str(path))
    assert to_data(window.flow.program) == to_data(program)
    assert window.flow.sensors.tracks == {"nacisk": [(0, 0)]}
    assert window.snapshot() == window.saved
    data["flow"]["program"]["functions"][0]["blocks"][0]["next"] = 77
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        decode(path, window.cfg, window.delay)


def test_file(tmp_path, monkeypatch, editor):
    from . import flow_ui

    path = tmp_path / "program"
    monkeypatch.setattr(flow_ui.QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    editor.change(lambda: setattr(editor.flow, "program", branch()))
    editor.save()
    saved = path.with_suffix(".json")
    assert to_data(loads(saved.read_text(encoding="utf-8"))) == to_data(branch())
    editor.change(lambda: setattr(editor.flow, "program", Program()))
    editor.open_file(saved)
    assert len(editor.function.blocks) == 5
    saved.write_text("{}", encoding="utf-8")
    before = to_data(editor.flow.program)
    editor.open_file(saved)
    assert "Uszkodzony" in editor.status.text() and to_data(editor.flow.program) == before
    editor.open_file(tmp_path / "brak.json")
    assert "Nie można odczytać" in editor.status.text()


# Debugger


def play_out(window):
    while window.timer.isActive():
        window.timer.stop()
        window.step()


@pytest.fixture
def debugger(window, editor):
    editor.change(lambda: setattr(editor.flow, "program", with_function(calls=[dict(kat="60°", postoj="80 ms")])))
    return editor.debugger


def test_debugger_steps_and_breaks(window, editor, debugger):
    editor.select_function("Obrót")
    editor.select(3)
    QTest.keyClick(editor, Qt.Key_F9)
    editor.select_function(MAIN)
    assert debugger.breaks == {("Obrót", 3)}
    QTest.keyClick(editor, Qt.Key_F5)
    shown = set()
    while window.timer.isActive():
        window.timer.stop()
        window.step()
        shown.add(editor.diagram.active)
    # Po zatrzymaniu edytor otwiera podprogram i wskazuje następny blok.
    assert editor.name == "Obrót" and editor.diagram.active == 3 and editor.diagram.stops == {3}
    assert window.q[0] == 60 and "punkt przerwania" in editor.status.text()
    values = [[debugger.variables.item(i, k).text() for k in range(3)] for i in range(debugger.variables.rowCount())]
    assert ["Obrót", "kat", "60°"] in values and ["następny blok", "Czas: postoj", "80 ms"] in values
    assert debugger.trace.rowCount() == 5
    debugger.go("run")
    play_out(window)
    assert debugger.session.next is None and editor.diagram.active is None
    debugger.go("run")
    assert "już się skończył" in editor.status.text()
    debugger.reveal(debugger.trace.item(1, 0))
    assert editor.name == MAIN and editor.selected() == [2]


def test_active_block_follows_motion(window, editor):
    editor.add("Oś")
    editor.fields["angle"].setText("110°")
    editor.commit()
    editor.add("Czekaj")
    editor.run()
    seen = []  # bez dojazdu do pierwszej próbki
    while window.timer.isActive():
        seen.append(editor.diagram.active)
        window.timer.stop()
        window.step()
    assert [b for i, b in enumerate(seen) if b and seen[i - 1] != b] == [2, 3]
    assert editor.diagram.active is None


def test_checkpoint_moves_arm_back(monkeypatch, window, editor, debugger):
    from . import debug_ui

    monkeypatch.setattr(debug_ui.QInputDialog, "getText", lambda *a, **k: ("Przed obrotem", True))
    for _ in range(4):
        debugger.go("step")
    before = window.q.copy()
    debugger.keep()
    debugger.go("step")
    QTest.keyClick(editor, Qt.Key_Escape)  # w połowie ruchu
    assert window.q != debugger.session.machine.q
    debugger.points.setCurrentRow(0)
    debugger.recall()
    assert window.q == before and debugger.session.next == ("Obrót", 2)
    debugger.go("run")
    play_out(window)
    assert window.q[0] == 100
    debugger.forget()
    assert debugger.points.count() == 0
    debugger.restart()
    assert debugger.session is None and window.q == before


def test_change_ends_session(window, editor, debugger):
    window.confirm = lambda: True
    debugger.go("step")
    editor.select_function("Obrót")
    editor.change(lambda: editor.function.arrange())  # sam układ nie przerywa próby
    assert debugger.session is not None
    editor.select(3)
    debugger.toggle()
    editor.remove()
    assert debugger.session is None and debugger.breaks == set()
    debugger.go("step")
    debugger.seed.setValue(4)
    assert debugger.session is None
    window.projects.new()
    assert editor.flow.program.empty


def test_rejected_motion_rolls_back(window, debugger):
    for _ in range(4):
        debugger.go("step")
    count = len(debugger.session.trace)
    window.play = lambda *a, **k: 0
    debugger.go("step")
    assert len(debugger.session.trace) == count and debugger.session.next == ("Obrót", 2)
    assert "kontrolę trasy" in debugger.editor.status.text()


def test_trace_files(tmp_path, monkeypatch, window, editor, debugger):
    from . import debug_ui

    path = {"p": tmp_path / "a"}
    monkeypatch.setattr(debug_ui.QFileDialog, "getSaveFileName", lambda *a: (str(path["p"]), ""))
    monkeypatch.setattr(debug_ui.QFileDialog, "getOpenFileName", lambda *a: (str(path["p"]), ""))
    debugger.save_jsonl()
    assert "Najpierw" in editor.status.text()
    debugger.go("run")
    play_out(window)
    debugger.save_jsonl()
    debugger.save_csv()
    assert (tmp_path / "a.csv").read_bytes().startswith(b"\xef\xbb\xbfnr;")
    path["p"] = tmp_path / "a.jsonl"
    debugger.pick_compare()
    assert "Ślad zgodny" in editor.status.text()
    debugger.pick_replay()
    assert "Powtórzony przebieg zgodny" in editor.status.text()
    debugger.restart()
    editor.select_function("Obrót")
    editor.select(2)
    editor.fields["angle"].setText("70°")
    editor.commit()
    debugger.go("run")
    debugger.pick_compare()
    assert "Pierwsza różnica • Instrukcja 5 • czas" in editor.status.text()
    path["p"].write_text("{}", encoding="utf-8")
    debugger.pick_replay()
    assert "zapis" in editor.status.text().lower()


def test_physics_without_library(monkeypatch, window, editor, debugger):
    import sys

    monkeypatch.setitem(sys.modules, "pybullet", None)
    debugger.physics.setChecked(True)
    debugger.go("step")
    assert "PyBullet" in editor.status.text() and debugger.session is None


def test_physics_lets_gripper_touch_block(window, editor, debugger):
    pytest.importorskip("pybullet")
    from .test_flow_world import BLOCK, CFG, STEPS, pose, program

    window.objects = [BLOCK.obstacle()]
    editor.change(lambda: setattr(editor.flow, "program", program()))
    window.pose(list(pose(CFG, BLOCK, *STEPS[0], 1)[1:]))
    debugger.physics.setChecked(True)
    debugger.go("run")
    assert window.timer.isActive(), window.statusBar().currentMessage()
    play_out(window)
    assert debugger.session.next is None and debugger.session.places()[0][2] > 80

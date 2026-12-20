import csv
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import assembly, draw_model, risks
from host.simulation.workbench import SHAPES, Obstacle, compile_moves, instruction, read_scene, scene_json
from host.studio import Studio
from host.ui import telemetry
from host.ui.workbench import ProgramPanel

CFG = load_config()


@pytest.mark.parametrize("kind", SHAPES)
def test_round_trip(kind, tmp_path):
    size = (75, 25, 15) if kind == SHAPES[2] else (30, 30, 40)
    obj = Obstacle(kind, 150, -50, 20, *size, 45)
    path = tmp_path / "scene.json"
    path.write_text(scene_json([obj]), encoding="utf-8")
    assert read_scene(path) == [obj]
    points = obj.mesh().reshape(-1, 3)
    assert points[:, 2].min() == pytest.approx(20)
    center, frame, half = obj.box
    assert np.all(np.abs((points - center) @ frame) <= half + 1e-8)


@pytest.mark.parametrize(
    "data", ["[]", "{}", '{"version":1,"objects":[null]}', '{"version":1,"objects":[{}]}', "x" * 64001]
)
def test_bad_scene(data, tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text(data)
    with pytest.raises(ValueError):
        read_scene(path)


@pytest.mark.parametrize("value", [-1, 0, float("inf"), float("nan"), True])
def test_bad_dimension(value):
    with pytest.raises(ValueError):
        Obstacle(SHAPES[0], 0, 0, 0, value, 20, 10, 0)


def test_render_and_preflight_agree():
    obj = Obstacle(SHAPES[0], 0, 0, 0, 190, 190, 65, 20)
    parts = assembly(CFG.rest_angles, CFG)[0]
    pairs = risks(parts, [obj])
    assert ("podstawa_dol", "SC1") in pairs
    assert draw_model(CFG.rest_angles, CFG, objects=[obj])[1] == pairs
    assert ("klocek", "SC1") in risks(parts, [obj], obj.box)


def test_program():
    pose = list(CFG.rest_angles)
    pose[0] = 30
    rows = []
    for kind in ("Pozycja", "Otwórz", "Czekaj", "Zamknij", "HOME"):
        rows.append(instruction(kind, 0.2, pose, rows, CFG))
    assert rows[1] == rows[2]
    assert rows[1][-1] == CFG.joints[5].max_deg
    assert rows[3][-1] == CFG.joints[5].min_deg
    assert rows[-1][1:] == CFG.rest_angles
    result = compile_moves(rows, 2, CFG)
    assert len(result) == 10 and result[5][0] > 0.2
    assert rows[0][0] == 0.2
    with pytest.raises(ValueError):
        compile_moves(rows * 3, 20, CFG)


@pytest.mark.parametrize("n", [0, -1, True, 21])
def test_invalid_cycles(n):
    with pytest.raises(ValueError):
        compile_moves([[1, *CFG.rest_angles]] * 2, n, CFG)


def test_telemetry(monkeypatch, tmp_path):
    times = iter([10, 10.1, 10.2, 11.3, 11.4])
    monkeypatch.setattr(telemetry, "monotonic", lambda: next(times))
    history = telemetry.History()
    status = SimpleNamespace(timestamp=10, angles=[88] * 6, fsr=0)
    history.add([90] * 6, "USB", status=status)
    history.add([91] * 6, "USB", status=status)
    assert history.rows[-1][19] == pytest.approx(10)
    history.add([90] * 6, "USB", status=status, stopped=True)
    history.add([90] * 6, "Rozłączono", status=status)
    path = tmp_path / "dane.csv"
    history.save(path)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f, delimiter=";"))
    assert all(len(row) == 25 for row in rows)
    assert rows[1][4] == "0" and rows[1][13] == "88"
    assert rows[3][4] == rows[3][13] == rows[4][5] == ""
    assert len(history.events) == 3


def test_stop_priority():
    app = Mock()
    Studio.stop_all(app)
    app.live.stop.assert_called_once()
    app.program.stop.assert_not_called()
    app.live.session = None
    Studio.stop_all(app)
    app.program.stop.assert_called_once()
    app.show.stop.assert_called_once()


def test_program_guard():
    p = ProgramPanel.__new__(ProgramPanel)
    p.app = app = Mock()
    app.live.session = None
    app.cfg = CFG
    app.show.moves = [[1, *CFG.rest_angles]] * 2
    app.values = [Mock() for _ in range(6)]
    p.panel = app.tabs.select.return_value = "program"
    p.timer = None
    p.guard = Mock()
    p.cycles = Mock()
    p.cycles.get.return_value = "2"
    p.info = Mock()
    app.has_warning = True
    app.warning.get.return_value = "SC1"
    p.run()
    assert "SC1" in p.info.set.call_args.args[0]
    app.root.after.assert_not_called()
    app.live.session = Mock()
    p.run()
    app.draw.assert_called_once()


@pytest.mark.parametrize("ik", [True, False])
def test_gesture_import(ik):
    from host.simulation.workbench import from_gestures
    from host.studio import DEMO

    rows = from_gestures(DEMO, CFG, ik)
    assert 2 < len(rows) < 180
    assert len(compile_moves(rows, 1, CFG)) == len(rows)


def test_report():
    h = telemetry.History()
    assert h.report()["srednia_fps"] is None
    h.add([90] * 6, "USB", "SC1", fps=18)
    h.add([90] * 6, "USB", fps=32)
    report = h.report()
    assert report["srednia_fps"] == 25
    assert report["probki_z_ostrzezeniem"] == report["probki_ponizej_20_fps"] == 1
    assert report["probki_usb_bez_swiezej_pozycji"] == 2

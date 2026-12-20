from unittest.mock import Mock

import numpy as np
import pytest

from host.config import load_config
from host.simulation.assembly import draw_model
from host.simulation.target import pick_xy, target_plan, trace_plan
from host.simulation.workbench import Obstacle
from host.studio import Studio
from host.ui.target import Target

CFG = load_config()
BLOCK = Obstacle("Prostopadłościan", 180, 0, 0, 60, 90, 90, 0)


@pytest.mark.parametrize(
    "az,el,zoom,equipment", [(0, 85, 1, True), (-27, 22, 1.3, False), (45, -45, 0.7, True)]
)
def test_pick(az, el, zoom, equipment):
    a, e = np.radians([az, el])
    x, y, z = 180, -30, 60
    u = 430 + 0.65 * zoom * (x * np.cos(a) + y * np.sin(a))
    v = 327 + 0.65 * zoom * (
        (x * np.sin(a) - y * np.cos(a)) * np.sin(e) - (z - (130 if equipment else 155)) * np.cos(e)
    )
    assert pick_xy(u, v, z, az, el, zoom, equipment) == pytest.approx((x, y))


def test_side_view_rejected():
    with pytest.raises(ValueError):
        pick_xy(300, 300, 30, 0, 0, 1, True)


@pytest.mark.parametrize("xyz", [[-10, 0, 60], [600, 0, 60], [0, 0, -1], [np.nan, 20, 0]])
def test_bad_target(xyz):
    with pytest.raises(ValueError):
        target_plan(CFG, CFG.rest_angles, xyz, -90)


def test_trace_and_obstacle():
    rows = target_plan(CFG, CFG.rest_angles, [180, 0, 60], -90)
    path = list(trace_plan(rows, CFG, []))
    assert np.allclose(path[-1][1], [180, 0, 60])
    assert not any(pairs for _, _, pairs in path)
    assert rows[-1][-2:] == CFG.rest_angles[-2:]
    blocked = next(t for t, _, pairs in trace_plan(rows, CFG, [BLOCK]) if pairs)
    assert 0 < blocked < rows[-1][0]
    plain, _ = draw_model(CFG.rest_angles, CFG, objects=[BLOCK])
    marked, _ = draw_model(CFG.rest_angles, CFG, objects=[BLOCK], path=[p for _, p, _ in path], zones=True)
    assert np.count_nonzero(plain != marked) > 1000


def test_navigation_lock():
    app = Mock()
    app.nav = {i: Mock() for i in range(9)}
    Studio.set_live_navigation(app, True)
    for i, button in app.nav.items():
        if i in (1, 5):
            button.configure.assert_not_called()
        else:
            button.configure.assert_called_once_with(state="disabled")


def test_target_stop():
    target = Target.__new__(Target)
    target.app = Mock()
    target.timer = "pending"
    target.path = [1]
    target.loads = [1]
    target.chart = target.info = Mock()
    target.stop()
    target.app.root.after_cancel.assert_called_once_with("pending")
    assert not target.path and not target.loads and target.timer is None


def test_route_limits_and_index():
    from host.simulation.target import route_plan

    valid = (180, 0, 60, -90)
    for points in ([], [valid] * 200):
        with pytest.raises(ValueError):
            route_plan(CFG, CFG.rest_angles, points)
    with pytest.raises(ValueError, match="Punkt 2"):
        route_plan(CFG, CFG.rest_angles, [valid, (600, 0, 60, -90)])


@pytest.mark.parametrize("blocked", [False, True])
def test_route_export(tmp_path, monkeypatch, blocked):
    from host.simulation.show import read_moves, sample

    path = tmp_path / "route.json"
    dialog = Mock(return_value=str(path))
    monkeypatch.setattr("host.ui.target.filedialog.asksaveasfilename", dialog)
    panel = Target.__new__(Target)
    app = panel.app = Mock(cfg=CFG, has_warning=False, moments=None, objects=[BLOCK] if blocked else [])
    app.values = [Mock() for _ in CFG.rest_angles]
    for v, a in zip(app.values, CFG.rest_angles):
        v.get.return_value = a
    panel.ready = Mock(return_value=True)
    panel.timer = None
    panel.path, panel.loads, panel.via = [], [], []
    panel.fields = [Mock() for _ in range(4)]
    panel.listing, panel.chart, panel.info = Mock(), Mock(), Mock()
    for field, value in zip(panel.fields, ["165", "110", "60", "-90"]):
        field.get.return_value = value
    panel.add()
    assert len(panel.via) == 1
    panel.fields[0].get.return_value = "180,0"
    panel.fields[1].get.return_value = "0"
    panel.check(export=True)
    for _ in range(100):
        if panel.timer is None:
            break
        panel.batch()
    assert panel.timer is None
    assert panel.duration == sum(row[0] for row in panel.rows[1:])
    if blocked:
        dialog.assert_not_called()
        assert "Odcinek 2" in panel.info.set.call_args.args[0]
    else:
        rows = read_moves(path, CFG)
        assert rows == panel.rows and len(rows) == 3
        assert sample(rows, rows[1][0])[1] == pytest.approx(rows[1][1:])
        assert np.allclose(panel.path[-1], [180, 0, 60])
        panel.run = True
        panel.last = 0
        panel.elapsed = rows[1][0]
        panel.tick()
        app.root.after.assert_called_with(25, panel.tick)
        panel.elapsed = panel.duration
        panel.tick()
        app.program.display.assert_called_with(rows[-1][1:])
    panel.listing.current.return_value = 0
    panel.remove()
    assert not panel.via

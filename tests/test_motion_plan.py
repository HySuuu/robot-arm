from dataclasses import replace

import numpy as np
import pytest

from host.config import load_config
from host.ik import solve_tip_2d
from host.simulation.assembly import assembly
from host.simulation.scene import geometry
from host.simulation.show import jenga, plan, sample


@pytest.mark.parametrize("pitch", [-90, -80, -70])
def test_tip_target(pitch):
    cfg = load_config()
    assert cfg.kinematics.l_tool_mm == 178.85
    ik = solve_tip_2d(180, 35, desired_pitch_deg=pitch, cfg=cfg)
    assert ik.reachable and ik.within_limits
    assert ik.pose.tip == pytest.approx((180, 35))
    for base in (35, 90, 150):
        angles = [base, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, 125, 90]
        points, ends, _ = geometry(angles, cfg)
        _, tip, _ = assembly(angles, cfg)
        np.testing.assert_allclose(tip, ends.mean(axis=0), atol=1e-8)
        np.testing.assert_allclose(tip, points[-1], atol=1e-8)


def test_old_geometry():
    cfg = load_config()
    cfg = replace(cfg, kinematics=replace(cfg.kinematics, l_tool_mm=95))
    with pytest.raises(ValueError, match="178.85"):
        assembly(cfg.rest_angles, cfg)


@pytest.mark.parametrize("axis", range(6))
@pytest.mark.parametrize("distance", [1, 70])
def test_limits(axis, distance):
    cfg = load_config()
    a = [j.min_deg for j in cfg.joints]
    b = a.copy()
    b[axis] += distance
    rows = [[1, *a], [0.1, *b], [20, *a]]
    result = plan(rows, cfg)
    dt = result[1][0]
    assert rows[1][0] == 0.1 and result[2][0] == 20
    assert dt >= 0.1
    if distance == 70 and axis == 0:
        assert dt == pytest.approx(1.05 ** 0.5)
    assert sample(result, dt)[1] == pytest.approx(b)
    angles = np.array([sample(result, t)[1] for t in np.linspace(0, dt, 501)])
    v = np.diff(angles, axis=0) / (dt / 500)
    acc = np.diff(v, axis=0) / (dt / 500)
    vmax = np.array(cfg.firmware.max_speed_deg_s)
    assert np.all(abs(v) <= vmax + 1e-6)
    assert np.all(abs(acc) <= vmax / cfg.kinematics.simulation_ramp_s + 1e-6)


@pytest.mark.parametrize("width", [25, 75])
def test_show_timing(width):
    cfg = load_config()
    rows = jenga(cfg, width=width)
    assert plan(rows, cfg) == rows


@pytest.mark.parametrize("value", ["0", ".nan", ".inf", "-1"])
def test_invalid_ramp(tmp_path, value):
    path = tmp_path / "bad.yaml"
    path.write_text(f"kinematics:\n  simulation_ramp_s: {value}\n")
    with pytest.raises(ValueError, match="simulation_ramp_s"):
        load_config(path)


def test_show_panel_offline(monkeypatch):
    from unittest.mock import Mock

    from host.simulation.show import Stats
    from host.ui.show_panel import ShowPanel

    panel = ShowPanel.__new__(ShowPanel)
    app = panel.app = Mock()
    app.cfg = load_config()
    app.live.session = None
    panel.panel = "show"
    app.tabs.select.return_value = "show"
    app.values = [Mock() for _ in range(6)]
    app.has_warning = False
    app.trail = []
    app.record.side_effect = lambda: app.trail.append(np.zeros(3))
    panel.timer = panel.rows = None
    panel.info = Mock()
    panel.stats = Stats()
    panel.moves = [[1, 55, *app.cfg.rest_angles[1:]], [0.1, 125, *app.cfg.rest_angles[1:]]]
    clock = iter([0, 0, 0.2, 0.4, 0.6, 0.8, 1, 1.2])
    monkeypatch.setattr("host.ui.show_panel.monotonic", lambda: next(clock))
    panel.start()
    assert panel.adjusted == 1
    for _ in range(6):
        panel.tick()
    assert panel.stats.runs == 1 and panel.timer is None
    assert panel.stats.seconds == pytest.approx(1.05 ** 0.5)
    app.values[0].set.assert_called_with(125)
    assert panel.moves[1][0] == 0.1

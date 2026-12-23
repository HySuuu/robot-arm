from dataclasses import replace

import numpy as np
import pytest

from host.config import load_config
from host.simulation.inertia import bodies
from tools import dynamics_report

from .dynamics import UNIT, stretch, study
from .rigid import carried, friction, inverse_dynamics, joints

CFG = load_config()


def random_motion(n=40):
    rng = np.random.default_rng(1)
    q = rng.uniform(*np.array(CFG.joint_limits).T, (n, 6))
    return joints(CFG, q), rng.uniform(-3, 3, (n, 5)), rng.uniform(-20, 20, (n, 5))


def test_random_motion_matches_pybullet():
    pytest.importorskip("pybullet")
    angles, speed, accel = random_motion()
    load = np.where(np.arange(len(angles)) % 2, 0.018, 0.0)
    own = inverse_dynamics(CFG, angles, speed, accel, bodies(CFG), load)
    other = dynamics_report.bullet(CFG, angles, speed, accel, bodies(CFG), load)
    assert np.abs(own).max() > 1 and own == pytest.approx(other, abs=1e-9)


def test_power_equals_energy_change():
    """Praca momentów wzdłuż gładkiego ruchu równa się zmianie energii, niezależnie od PyBullet."""
    parts = bodies(CFG)
    t = np.linspace(0, 1, 4001)
    size = np.array([1.0, 0.4, -0.5, 0.6, 1.2])
    start = joints(CFG, np.array([CFG.rest_angles], float))
    angles = start + size * (1 - np.cos(np.pi * t))[:, None] / 2
    speed = size * (np.pi * np.sin(np.pi * t))[:, None] / 2
    accel = size * (np.pi**2 * np.cos(np.pi * t))[:, None] / 2
    torque = inverse_dynamics(CFG, angles, speed, accel, parts, 0.018)
    work = np.trapezoid((torque * speed).sum(1), t) if hasattr(np, "trapezoid") else np.trapz((torque * speed).sum(1), t)
    # Ruch zaczyna się i kończy w spoczynku, więc praca idzie wyłącznie na zmianę wysokości.
    path = start + size * np.linspace(0, 1, 4001)[:, None]
    still = np.zeros_like(path)
    lift = inverse_dynamics(CFG, path, still, still, parts, 0.018) @ size
    assert work == pytest.approx(lift.mean(), abs=1e-3) and abs(work) > 0.01


def rows():
    return [[140, 100, 90, 70, 120, 150], [60, 60, 95, 110, 30, 60]]


def test_models_and_slowdown():
    results = {m: study(CFG, CFG.rest_angles, rows(), [0.4, 0.4], limits=(4, 14, 12, 5), model=m) for m in ("punktowy", "bryły", "napędy")}
    assert results["bryły"].static == pytest.approx(results["punktowy"].static, abs=0.4)
    assert not results["bryły"].dry.any() and np.abs(results["napędy"].dry).max() == pytest.approx(0.05 / UNIT, rel=0.02)
    assert np.abs(results["napędy"].inertia).max() > np.abs(results["bryły"].inertia).max()
    r = results["napędy"]
    k = r.factor
    assert k > 1 and np.max(np.abs(r.series(k)[1]) / r.thresholds) == pytest.approx(1, abs=1e-6)
    with pytest.raises(ValueError):
        study(CFG, CFG.rest_angles, rows(), [1, 1], model="inny")


def test_slowdown_quadratic():
    limit = np.array([10.0])
    assert stretch(np.array([[2.0]]), np.array([[32.0]]), limit) == pytest.approx(2)
    # 0 + 15 x + 10 x² = 10 -> x = 0.5
    assert stretch(np.array([[0.0]]), np.array([[10.0]]), limit, np.array([[15.0]])) == pytest.approx(2)
    # Tarcie i bezwładność przeciwnych znaków: po drodze suma nie przekracza progu.
    assert stretch(np.array([[0.0]]), np.array([[-8.0]]), limit, np.array([[12.0]])) == 1
    assert stretch(np.array([[10.0]]), np.array([[1.0]]), limit) is None


def test_load_follows_jaws():
    g = CFG.gripper
    widths = [25, 25, 60, 40, 25, 25, 50, 25]
    q = np.tile(np.array(CFG.rest_angles, float), (len(widths), 1))
    q[:, 5] = 90 + (np.array(widths) - g.w_center) / (g.mm_per_deg * g.direction)
    assert carried(CFG, q, 25).tolist() == [False, False, False, False, True, True, False, True]
    closed, opened = q[4].tolist(), q[2].tolist()
    r = study(CFG, opened, [closed, opened], [0.4, 0.4], width=25)
    assert set(r.load) == {0.0, 18.0} and r.load[0] == 0 == r.load[-1]
    full = study(CFG, opened, [closed, opened], [0.4, 0.4])
    held = r.load > 0
    assert r.static[held] == pytest.approx(full.static[held]) and (r.static[~held, 2] < full.static[~held, 2]).all()


def test_friction_opposes_motion():
    speed = np.radians([[30.0] * 5, [-30.0] * 5, [0.0] * 5])
    dry, viscous = friction(CFG.drives, speed)
    assert (dry[0] > 0).all() and dry[1] == pytest.approx(-dry[0]) and not dry[2].any()
    assert viscous[0] == pytest.approx(np.array(CFG.drives.viscous_nm_s) * np.radians(30))


def test_backlash():
    free, held, pressed = dynamics_report.backlash(CFG, CFG.rest_angles, 2000)
    assert not pressed[0] and pressed[1]  # podstawy nie dociska ciężar
    assert dynamics_report.spread(held)[1] < dynamics_report.spread(free)[1]
    assert held[:, 2].max() < 0  # ciężar opuszcza końcówkę
    tight = replace(CFG, drives=replace(CFG.drives, backlash_deg=(0.0,) * 5))
    assert np.abs(dynamics_report.backlash(tight, CFG.rest_angles, 100)[0]).max() == 0


def test_report(tmp_path):
    dynamics_report.report(tmp_path, count=200)
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert "są założeniami, nie pomiarem" in text and "Wydruków nie zważono" in text
    assert (tmp_path / "momenty.csv").read_text(encoding="utf-8").count("\n") > 200

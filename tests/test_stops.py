"""Etapy 264 i 265: utrata USB z klockiem i strategie zatrzymania."""

import math

import numpy as np
import pytest

from host.config import load_config
from host.serial_link import SerialLink
from host.simulation.show import sample
from studio3.stops import STRATEGIES, analyse, payload_box, phases, simulate, targets
from tests.firmware_port import FirmwarePort, build

CFG = load_config()
PHASES = phases(CFG)


def test_usb_loss_matches_firmware(tmp_path):
    """Host steruje skompilowanym firmware, port znika w połowie przenoszenia klocka."""
    phase = PHASES[1]
    uno = FirmwarePort(build(tmp_path))
    try:
        link = SerialLink.from_config(CFG, port="COM9", serial_factory=lambda *_: uno)
        link.connect()
        assert link.send_resume()
        for _ in range(40):
            link.send_angles(phase.rows[0][1:])
            uno.wait(100)
        uno.track.clear()
        sent = -1
        before = round(phase.at * 100)
        for tick in range(before + 251):
            due = math.floor(tick * 0.01 * CFG.serial.send_hz + 1e-9)
            if tick <= before and due != sent:
                sent = due
                assert link.send_angles(sample(phase.rows, due / CFG.serial.send_hz)[1])
            if tick == before + 1:
                uno.unplugged = True
                assert not link.send_angles(phase.rows[-1][1:]) and link.interlock
            uno.wait(10)
        real = np.array(uno.track)
    finally:
        uno.stop()
    model = np.array([angles for _, angles, _ in targets(CFG, phase, "zatrzymanie", 2.5)])
    assert model.shape == real.shape
    assert np.abs(model[: before + 40] - real[: before + 40]).max() < 0.01
    # Ramka trafia do atrapy przed zwiększeniem zegara, stąd do jednego kroku różnicy.
    model, real = model[before + 40 :], real[before + 40 :]
    assert min(np.abs(model - real).max(), np.abs(model[1:] - real[:-1]).max()) < 0.01
    assert real[-1][5] == pytest.approx(real[0][5])  # klocek nadal zaciśnięty
    assert (real[5:] == real[5]).all()  # stoi od upływu 500 ms


def test_commanded_motion_after_event():
    phase = PHASES[4]

    def after(name):
        return np.array([a for t, a, _ in targets(CFG, phase, name, 1.5) if t >= -1e-9])

    assert np.ptp(after("stop")[:, :5], axis=0).max() == 0
    brake = np.diff(after("hamowanie")[:, 0])
    assert brake[0] > 0.5 and (np.diff(brake) <= 1e-9).all() and brake[-1] == 0
    hold = after("zatrzymanie")
    assert (hold[60:] == hold[60]).all()
    masks = [on for t, _, on in targets(CFG, phase, "rozruch", 2.5) if t > 0]
    assert masks[0].tolist() == [True] + [False] * 5 and masks[-1].all()
    assert not any(on.any() for t, _, on in targets(CFG, phase, "bez_impulsow", 1) if t > 0)


def test_box_is_between_jaws():
    center, axes, half = payload_box(PHASES[0].rows[2][1:], CFG)
    assert center[2] == pytest.approx(7.5, abs=0.05)
    assert abs(axes[2, 2]) == pytest.approx(1)
    assert half.tolist() == [37.5, 12.5, 7.5]


def test_bad_input():
    for kwargs in (dict(seconds=0), dict(payload=-1), dict(stiffness=1), dict(seconds=float("nan"))):
        with pytest.raises(ValueError):
            simulate(CFG, PHASES[0], "stop", **kwargs)
    with pytest.raises(ValueError):
        simulate(CFG, PHASES[0], "inna")


def test_static_torque_matches_budget():
    """Po STOP moment barku i łokcia odpowiada niezależnemu modelowi statyki."""
    pytest.importorskip("pybullet")
    from host.ik import forward_kinematics_from_servos
    from host.simulation.loads import budget, shoulder_load

    _, q, _, static = simulate(CFG, PHASES[3], "stop")
    pose = forward_kinematics_from_servos(q[-1], CFG.kinematics)
    pitches = np.cumsum([pose.theta1_deg, pose.theta2_deg, pose.theta3_deg])
    assert static[1] == pytest.approx(shoulder_load(budget()[1], pitches)[1], abs=0.05)
    assert static[0] == pytest.approx(0, abs=0.01)


def test_report_conclusions():
    """Wnioski z docs/48_zatrzymanie.md, sprawdzone także dla sztywniejszego serwa."""
    pytest.importorskip("pybullet")
    over = PHASES[2]
    for stiffness in (30, 60):
        home = analyse(CFG, over, "powrot", stiffness=stiffness)
        # Wieża stoi dalej od osi niż na poprzedniej płycie, więc powrót jej nie trąca, ale to długi ruch.
        assert home["kolizja"] is None and home["droga_mm"] > 150
        for name in ("stop", "zatrzymanie", "hamowanie"):
            hold = analyse(CFG, over, name, stiffness=stiffness)
            assert hold["kolizja"] is None and hold["droga_mm"] < 10 and hold["zapas_chwytu_N"] > 0
    boot = analyse(CFG, over, "rozruch")
    assert boot["kolizja"] and max(boot["moment_kgfcm"]) == pytest.approx(16)
    assert analyse(CFG, over, "bez_impulsow")["kolizja"]
    assert len(STRATEGIES) == 6

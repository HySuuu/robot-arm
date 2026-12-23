import csv
import math

import pytest

from host.config import load_config
from host.simulation.materials import SURFACES, Surface, pair

pytest.importorskip("pybullet")

from tools import grasp_trials

from .grasp import PHASES, SLIP_MM, Spread, Trial, draw, grasp, jaw_force, series
from .physics import G, arm

CFG = load_config()


def test_force_comes_from_torque():
    # Praca zębatki: moment na radian równa się naciskowi razy zmiana rozwarcia 30 mm.
    assert jaw_force(CFG, 1.8) == pytest.approx(0.6, rel=1e-4)
    for torque in (0.9, 1.8, 6):
        r = grasp(CFG, Trial(torque_ncm=torque))
        assert r["nacisk_N"] == pytest.approx(jaw_force(CFG, torque), rel=0.02) and r["utrzymany"]
        assert r["uniesienie_mm"] == pytest.approx(60, abs=0.5)


def test_hold_depends_on_friction_limit():
    mu = pair(SURFACES["guma"], SURFACES["drewno"])
    limit = 0.018 * G / (2 * mu) / jaw_force(CFG, 1)  # moment na granicy utrzymania
    weak, strong = (grasp(CFG, Trial(torque_ncm=limit * k, acceleration=0)) for k in (0.9, 1.15))
    assert not weak["utrzymany"] and weak["poslizg_faza"] == "podnoszenie" and weak["uniesienie_mm"] < 30
    assert strong["utrzymany"] and weak["zapas_N"] < 0 < strong["zapas_N"]


def test_slip_during_acceleration():
    # Próg z tarcia: m·√(g² + a²) = 2μN daje około 38 m/s².
    calm, fast = (grasp(CFG, Trial(acceleration=a)) for a in (30, 50))
    assert calm["utrzymany"] and calm["poslizg_mm"] < SLIP_MM
    assert not fast["utrzymany"] and fast["poslizg_faza"] == "rozpędzanie"
    assert 1.6 < fast["poslizg_s"] < 1.7 and fast["utrata_s"] is not None and fast["zapas_N"] < 0


def test_gap_and_deadband_prevent_grasp():
    assert grasp(CFG, Trial(close_mm=25.5))["nacisk_N"] == 0
    # Strefa ±2° zostawia szczęki 1 mm przed zadanym rozwarciem 24,5 mm.
    narrow, wide = (grasp(CFG, Trial(close_mm=24.5, deadband_deg=d)) for d in (0, 4))
    assert narrow["utrzymany"] and wide["nacisk_N"] == 0 and not wide["utrzymany"]


def test_pads():
    for stiffness in (3000, 20000):
        r = grasp(CFG, Trial(torque_ncm=3, pad_stiffness=stiffness))
        assert r["ugiecie_mm"] == pytest.approx(1000 * r["nacisk_N"] / stiffness, rel=0.1)
    assert grasp(CFG, Trial(pad="wydruk PETG"))["ugiecie_mm"] < 0.01
    # Ten sam nacisk utrzymuje 50 g w gumie, ale nie na gładkim wydruku.
    rubber, plastic = (grasp(CFG, Trial(mass_g=50, pad=p)) for p in ("guma", "wydruk PETG"))
    assert rubber["utrzymany"] and not plastic["utrzymany"]
    assert pair(SURFACES["guma"], SURFACES["drewno"]) == pytest.approx(0.6, abs=0.01)
    for wrong in ((-1,), (0.5, 0), (0.5, 100, math.inf)):
        with pytest.raises(ValueError):
            Surface(*wrong)


def test_late_servo_misses_grasp():
    late = grasp(CFG, Trial(delay_ms=1500))
    assert late["nacisk_N"] == 0 and not late["utrzymany"]


def test_draw_is_repeatable():
    trial = Trial()
    assert draw(trial, Spread(), 5, 3) == draw(trial, Spread(), 5, 3) != draw(trial, Spread(), 5, 4)
    rows = list(series(CFG, trial, count=3, seed=5))
    assert rows[2] == next(r for r in series(CFG, trial, count=3, seed=5) if r["proba"] == 2)
    assert len({r["mass_g"] for r in rows}) == 3
    with pytest.raises(InterruptedError):
        list(series(CFG, count=2, cancelled=lambda: True))
    for wrong in (dict(mass_g=0), dict(pad="papier"), dict(offset_mm=9), dict(acceleration=math.nan), dict(delay_ms=-1)):
        with pytest.raises(ValueError):
            Trial(**wrong)


def test_report_and_repeat(tmp_path, capsys):
    rows = grasp_trials.report(tmp_path, Trial(torque_ncm=0.55), count=12, seed=1)
    with (tmp_path / "proby.csv").open(encoding="utf-8", newline="") as handle:
        saved = list(csv.DictReader(handle, delimiter=";"))
    assert len(saved) == 12 and all(saved[0][k] != "" for k in grasp_trials.DRAWN)
    assert 0 < sum(r["utrzymany"] for r in rows) < 12
    assert grasp_trials.repeat(tmp_path, 7)[1]
    text = (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert "bez pomiaru chwytaka" in text and "z 12" in text
    grasp_trials.main([str(tmp_path), "--repeat", "3"])
    assert "Wynik zgodny z zapisem" in capsys.readouterr().out
    with pytest.raises(ValueError):
        grasp_trials.repeat(tmp_path, 99)


def test_arm_response():
    goal = [90, 45, 95, 90, 90, 90]
    plain = arm(CFG.rest_angles, CFG, target=goal, limit=3)
    slow = arm(CFG.rest_angles, CFG, target=goal, limit=3, lag_ms=1000)
    assert slow["blad_stopnie"] > plain["blad_stopnie"] + 3
    band = arm(CFG.rest_angles, CFG, target=goal, limit=3, deadband_deg=4)
    assert band["odchylka_zadania_deg"] == pytest.approx(2, abs=0.01)
    small = [*CFG.rest_angles[:1], CFG.rest_angles[1] - 1, *CFG.rest_angles[2:]]
    still = arm(CFG.rest_angles, CFG, target=small, limit=3, deadband_deg=4)
    assert still["odchylka_zadania_deg"] == pytest.approx(1, abs=0.01)


def test_sink_phases():
    rows = []
    grasp(CFG, sink=rows)
    assert tuple(dict.fromkeys(r[1] for r in rows)) == PHASES


def test_lab_window(window):
    from .lab import CASES, Lab, Run

    d = Lab(window)
    d.mode.setCurrentIndex(5)
    assert d.pad.count() == 3 and len(CASES) == 6
    d.job = Run(5, dict(acceleration=50, pad="guma"), CFG)
    d.job.run()
    assert not d.job.error
    d.complete()
    text = d.results.toPlainText()
    assert "rozpędzanie" in text and "Klocek utrzymany" in text and '"utrzymany": false' in d.report().decode()
    d.close()

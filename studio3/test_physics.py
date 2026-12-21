import pytest

pytest.importorskip("pybullet")
from host.config import load_config

from .physics import arm, grip, tower


def test_inverse():
    c = load_config()
    for q in (c.rest_angles, [90, 60, 80, 100, 90, 90]):
        r = arm(q, c)
        assert r["bullet_Nm"] == pytest.approx(r["analitycznie_Nm"], abs=0.0001)


def test_contacts():
    assert grip(0)["poslizg_mm"] > grip(0.8)["poslizg_mm"]
    assert tower(0)["spadlo"] < tower(6)["spadlo"]


def test_spring_and_limits():
    c = load_config()
    base = arm(c.rest_angles, c, compensate=False)
    spring = arm(c.rest_angles, c)
    assert spring["silnik_Nm"] < base["silnik_Nm"]
    assert spring["po_sprezynie_Nm"] == pytest.approx(spring["silnik_Nm"], abs=0.001)
    overload = arm(c.rest_angles, c, limit=0.15, payload=80)
    assert overload["nasycenie_s"] > 0
    assert overload["silnik_Nm"] <= 0.15 and overload["blad_stopnie"] > 1


def test_controlled_move():
    c = load_config()
    result = arm(c.rest_angles, c, target=[90, 45, 95, 90, 90, 90], limit=3, speed=1.2, acceleration=6)
    assert result["blad_stopnie"] < 0.1
    assert result["predkosc_rad_s"] <= 1.21
    assert result["przyspieszenie_rad_s2"] <= 6.01


def test_friction_threshold():
    slow = grip(acceleration=4)
    fast = grip(acceleration=50)
    assert slow["kontakt"] and slow["utrata_s"] is None
    assert fast["utrata_s"] is not None and not fast["kontakt"]
    assert slow["zapas_N"] > 0 > fast["zapas_N"]
    assert 38 < fast["prog_m_s2"] < 39


def test_bad_input():
    for fn in (
        lambda: grip(-0.1),
        lambda: tower(levels=1),
        lambda: grip(mass=0),
        lambda: tower(float("nan")),
    ):
        with pytest.raises(ValueError):
            fn()


def test_servo_hysteresis_delay_and_torque():
    import math

    from .physics import play_operator

    cfg = load_config()
    q = cfg.rest_angles
    goal = [90, 45, 95, 90, 90, 90]
    r = arm(q, cfg, target=goal, limit=3, backlash_deg=2)
    assert r["odchylka_zadania_deg"] == pytest.approx(1)
    assert r["lokiec_Nm"] > 0 and r["nadgarstek_Nm"] > 0
    assert arm(q, cfg, target=goal, delay_ms=2000)["blad_stopnie"] > 20
    out = play_operator(0, math.radians(10), 2)
    assert play_operator(out, math.radians(9), 2) == pytest.approx(out)
    assert play_operator(out, math.radians(6), 2) == pytest.approx(math.radians(7))
    with pytest.raises(ValueError):
        arm(q, cfg, delay_ms=-1)


def test_transport_release():
    from .physics import transport

    cfg = load_config()
    q = [*cfg.rest_angles[:5], 45]
    goal = [115, *q[1:]]
    held = transport(q, goal, cfg)
    released = transport(q, [*goal[:5], 90], cfg)
    assert held["kontakt"] and held["szczyt_a"] > 0
    assert held["utrata_s"] is None and released["utrata_s"] is not None
    assert released["poslizg_mm"] > held["poslizg_mm"]
    with pytest.raises(ValueError):
        transport(cfg.rest_angles, goal, cfg)


def test_directional_suite():
    from .physics import stability

    stable = stability(0, 3)
    fallen = stability(6, 3)
    assert stable["zaliczone"] == 4 and fallen["zaliczone"] == 0
    for angle in (0, 90, 180, 270):
        assert fallen[f"spadlo_{angle}"] > 0

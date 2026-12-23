"""Zatrzymanie ramienia z klockiem w różnych fazach ruchu. Symulacja offline, bez portu."""

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, contacts, risks
from host.simulation.collision import box_contacts
from host.simulation.loads import budget, springs
from host.simulation.scene import geometry
from host.simulation.servo import command
from host.simulation.show import motion_duration, plan, sample
from host.simulation.tower import Block, feeder, pose, route, slot

from .physics import DT, UNIT, grip, link_data, world

# Założenia, nie pomiary: moment graniczny przy ok. 5 V i prędkość własna serwa.
TORQUE = (10, 16, 16, 10)  # kgf·cm: podstawa, bark, łokieć, nadgarstek
SERVO_SPEED = math.radians(300)
STIFFNESS = 30  # rad/s, pasmo pętli położenia serwa
BRAKE_S = 0.15

STRATEGIES = {
    "powrot": "Utrata USB: po 500 ms powrót do spoczynku (firmware przed zmianą)",
    "zatrzymanie": "Utrata USB: po 500 ms zatrzymanie w miejscu (obecny firmware)",
    "stop": "STOP: natychmiastowe zatrzymanie (obecny firmware)",
    "hamowanie": "STOP z hamowaniem 150 ms",
    "bez_impulsow": "Brak impulsów PWM: reset Uno (obecny firmware), awaria I²C, odcięte zasilanie",
    "rozruch": "Reset Uno: od razu impulsy spoczynku, kanały co 400 ms (firmware przed zmianą)",
}


@dataclass
class Phase:
    name: str
    rows: list
    at: float
    placed: list


def phases(cfg):
    """Ostatni klocek wieży 3 × 3 oraz ruch na dalekim zasięgu bez wieży."""
    rows = route(cfg, feeder(cfg.block), slot(8, cfg.block))
    ends = np.cumsum([0] + [r[0] for r in rows[1:]])
    placed = [slot(i, cfg.block).obstacle() for i in range(8)]
    result = [
        Phase(name, rows, float(ends[i] + part * (ends[i + 1] - ends[i])), placed)
        for name, i, part in (
            ("podnoszenie", 2, 0.5),
            ("przenoszenie", 3, 0.5),
            ("opuszczanie nad wieżę", 4, 0.5),
            ("tuż nad miejscem", 4, 0.97),
        )
    ]
    a, b = (
        Block(270 * math.cos(math.radians(d)), 270 * math.sin(math.radians(d)), d + 90) for d in (-40, 40)
    )
    far = plan([pose(cfg, a, 60, 75, 1), pose(cfg, b, 60, 75, 1)], cfg)
    result.append(Phase("daleki zasięg 270 mm", far, motion_duration(far) / 2, []))
    return result


def targets(cfg, phase, strategy, seconds):
    """Kąty zadane serwom co krok firmware i maska kanałów z impulsami.

    Odtwarza rampę arm_logic.h: host wysyła cele 30 razy na sekundę, sterownik
    ogranicza prędkość każdej osi. Zgodność z kodem C++ sprawdza test.
    """
    dt = cfg.firmware.loop_dt_ms / 1000
    speed = np.asarray(cfg.firmware.max_speed_deg_s, float)
    rest = np.asarray(cfg.rest_angles, float)
    watchdog = cfg.serial.watchdog_ms / 1000
    startup = cfg.firmware.startup_delay_ms / 1000
    hz = cfg.serial.send_hz
    current = np.asarray(command(phase.rows[0][1:], cfg, False, False))
    before = round(phase.at / dt)
    goal = current.copy()
    velocity = np.zeros(6)
    last, sent = 0, -1.0
    for tick in range(before + round(seconds / dt) + 1):
        since = (tick - before) * dt
        on = np.ones(6, bool)
        if since <= 0:
            due = math.floor(tick * dt * hz + 1e-9) / hz
            if due != sent:
                sent, last = due, tick
                goal = np.asarray(command(sample(phase.rows, sent)[1], cfg, False, False))
        silent = (tick - last) * dt >= watchdog - 1e-9  # czas od ostatniej ramki
        if since <= 0:
            pass
        elif strategy == "powrot" and silent:
            goal = np.r_[rest[:5], current[5]]  # chwytak zostaje
        elif strategy == "stop" or (strategy == "zatrzymanie" and silent):
            goal = current.copy()
        elif strategy == "bez_impulsow":
            on[:] = False
        elif strategy == "rozruch":
            on = since >= np.arange(6) * startup
            current = np.where(on, rest, current)
            goal = current.copy()
        if strategy == "hamowanie" and since > 0:
            current = current + velocity * max(0, 1 - since / BRAKE_S) * dt
        else:
            moved = np.clip(goal - current, -speed * dt, speed * dt)
            velocity = moved / dt
            current = current + moved
        yield since, current.copy(), on


def simulate(cfg, phase, strategy, *, seconds=2.5, payload=18, stiffness=STIFFNESS):
    """Cztery osie w PyBullet. Bez tarcia przekładni, luzów i kontaktu z otoczeniem."""
    if strategy not in STRATEGIES:
        raise ValueError("Nieznana strategia")
    if not 0.5 <= seconds <= 6 or not 0 <= payload <= 200 or not 5 <= stiffness <= 100:
        raise ValueError("Parametry poza zakresem modelu")
    k = cfg.kinematics
    zero = np.array([90, k.shoulder_zero_deg, k.elbow_zero_deg, k.wrist_zero_deg])
    sign = np.array([1, k.shoulder_sign, k.elbow_sign, k.wrist_sign])
    lengths = np.array([k.l1_mm, k.l2_mm, k.l_tool_mm]) * 0.001
    rows, _ = budget(masses={"klocek": payload}, tool=cfg.tool)
    links = [(0.2, 0.0, [2e-4] * 3), *link_data(rows, lengths, cfg)]
    limit = np.asarray(TORQUE) * UNIT
    dt = cfg.firmware.loop_dt_ms / 1000
    stream = list(targets(cfg, phase, strategy, seconds))
    motion, peak, static = [], np.zeros(4), np.zeros(4)
    with world() as b:
        ident = [0, 0, 0, 1]
        robot = b.createMultiBody(
            baseMass=0,
            linkMasses=[m for m, _, _ in links],
            linkCollisionShapeIndices=[-1] * 4,
            linkVisualShapeIndices=[-1] * 4,
            linkPositions=[[0, 0, k.z_base_mm * 0.001], [0, 0, 0], [lengths[0], 0, 0], [lengths[1], 0, 0]],
            linkOrientations=[ident] * 4,
            linkInertialFramePositions=[[x, 0, 0] for _, x, _ in links],
            linkInertialFrameOrientations=[ident] * 4,
            linkParentIndices=[0, 1, 2, 3],
            linkJointTypes=[b.JOINT_REVOLUTE] * 4,
            linkJointAxis=[[0, 0, 1]] + [[0, -1, 0]] * 3,
        )
        start = np.radians((stream[0][1][:4] - zero) * sign)
        for i, (_, _, inertia) in enumerate(links):
            b.changeDynamics(robot, i, localInertiaDiagonal=inertia, linearDamping=0, angularDamping=0)
            b.resetJointState(robot, i, start[i])
            b.setJointMotorControl2(robot, i, b.VELOCITY_CONTROL, force=0)
        tick, clock = 0, 0.0
        end = len(stream) * dt
        while clock < end - 1e-9:
            tick = min(len(stream) - 1, int(clock / dt + 1e-9))
            since, wanted, on = stream[tick]
            reference = np.radians((wanted[:4] - zero) * sign)
            pos, vel = np.array([s[:2] for s in b.getJointStates(robot, range(4))]).T
            demand = np.clip(stiffness / 2 * (reference - pos), -SERVO_SPEED, SERVO_SPEED)
            accel = 2 * stiffness * (demand - vel)
            tau = np.array(b.calculateInverseDynamics(robot, pos.tolist(), vel.tolist(), accel.tolist()))
            spring = np.array([0, springs(math.degrees(pos[1]), cfg.springs)[1] * UNIT, 0, 0])
            motor = np.where(on[:4], np.clip(tau - spring, -limit, limit), 0)
            if since > 0:
                peak = np.maximum(peak, np.abs(motor))
            static = motor
            b.setJointMotorControlArray(
                robot, range(4), b.TORQUE_CONTROL, forces=(motor + spring).tolist()
            )
            b.stepSimulation()
            clock += DT
            pos = np.array([s[0] for s in b.getJointStates(robot, range(4))])
            motion.append((since, [*(np.degrees(pos) * sign + zero), *wanted[4:]]))
    return np.array([t for t, _ in motion]), np.array([q for _, q in motion]), peak / UNIT, static / UNIT


def payload_box(q, cfg):
    """Klocek trzymany za czoła, środek 4,5 mm nad końcami szczęk."""
    points, ends, roots = geometry(q, cfg)
    side = ends[1] - ends[0]
    side = side / np.linalg.norm(side)
    forward = ends[0] - roots[0]
    forward = forward / np.linalg.norm(forward)
    axes = np.column_stack([side, np.cross(forward, side), forward])
    return points[-1] - 4.5 * forward, axes, np.array([37.5, 12.5, 7.5])


def lowest(box):
    center, axes, half = box
    return float(center[2] - np.abs(axes[2]) @ half)


def analyse(cfg, phase, strategy, **kwargs):
    times, q, peak, static = simulate(cfg, phase, strategy, **kwargs)
    begin = int(np.searchsorted(times, 1e-9))
    tips = np.array([geometry(row, cfg)[0][-1] for row in q])
    acc = np.gradient(np.gradient(tips * 0.001, DT, axis=0), DT, axis=0)
    velocity = np.gradient(tips, DT, axis=0)

    hit = None
    last = None
    for i in range(begin, len(q)):
        if last is not None and np.max(np.abs(q[i] - last)) < 1 and i != len(q) - 1:
            continue
        last = q[i]
        box = payload_box(q[i], cfg)
        parts = assembly(q[i], cfg)[0]
        found = contacts(parts) + box_contacts(parts, box, "klocek", pads=True)
        if phase.placed:
            found = risks(parts, phase.placed, box) + box_contacts(parts, box, "klocek", pads=True)
        # Końce szczęk mają nominalnie 3 mm zapasu nad blatem podczas chwytu.
        if lowest(box) < -0.5 or tips[i][2] < -0.5:
            found.append(("klocek", "blat"))
        if found:
            hit = (float(times[i]), found[0], float(np.linalg.norm(velocity[i])))
            break

    # Siły bezwładności w układzie szczęk do czasu pierwszego kontaktu.
    stop = len(q) if hit is None else int(np.searchsorted(times, hit[0]))
    profile = [(0.0, 0.0, 0.0, 25.0)] * 30
    lead = max(0, begin - 48)
    for i in range(lead, max(stop, begin + 2)):
        ends = geometry(q[i], cfg)[1]
        side = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
        along = float(acc[i] @ side)
        shear = acc[i] - along * side
        profile.append((float(np.hypot(shear[0], shear[1])), along, float(shear[2]), 25.0))
    held = grip(profile=profile + [(0.0, 0.0, 0.0, 25.0)] * 24, mass=kwargs.get("payload", 18) or 18)
    travel = np.linalg.norm(np.diff(tips[begin:stop], axis=0), axis=1).sum()
    return dict(
        faza=phase.name,
        strategia=strategy,
        droga_mm=float(travel),
        przyspieszenie_m_s2=float(np.linalg.norm(acc[begin : max(stop, begin + 2)], axis=1).max()),
        moment_kgfcm=[round(float(v), 2) for v in peak],
        trzymanie_kgfcm=[round(float(v), 2) for v in static],
        zapas_chwytu_N=held["zapas_N"],
        klocek_utracony=held["utrata_s"] is not None,
        kolizja=None if hit is None else dict(czas_s=hit[0], elementy=list(hit[1]), predkosc_mm_s=hit[2]),
        obnizenie_mm=float(tips[begin][2] - tips[begin : max(stop, begin + 1)][:, 2].min()),
    )


def study(cfg, **kwargs):
    return [analyse(cfg, phase, name, **kwargs) for phase in phases(cfg) for name in STRATEGIES]


def number(value, digits=0):
    return f"{value:.{digits}f}".replace(".", ",").replace("-", "−")


def table(results):
    lines = [
        "| Faza | Strategia | Droga końcówki | Pierwszy kontakt | Przyspieszenie | Zapas chwytu |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        hit = r["kolizja"]
        contact = "brak"
        if hit:
            contact = (
                f"{hit['elementy'][0]} / {hit['elementy'][1]} po {number(hit['czas_s'], 2)} s, "
                f"{number(hit['predkosc_mm_s'])} mm/s"
            )
        lines.append(
            f"| {r['faza']} | {r['strategia']} | {number(r['droga_mm'])} mm | {contact} | "
            f"{number(r['przyspieszenie_m_s2'], 1)} m/s² | {number(r['zapas_chwytu_N'], 2)} N |"
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Zapisz pełne wyniki do nowego pliku")
    parser.add_argument("--stiffness", type=float, default=STIFFNESS, help="Pasmo pętli serwa w rad/s")
    parser.add_argument("--payload", type=float, default=18, help="Masa klocka w g")
    args = parser.parse_args(argv)
    results = study(load_config(), stiffness=args.stiffness, payload=args.payload)
    print(table(results))
    if args.json:
        with args.json.open("x", encoding="utf-8") as stream:
            json.dump(results, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()

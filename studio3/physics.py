"""Doświadczenia SI. Masa i położenie pochodzą z budżetu R2."""

from contextlib import contextmanager
import math

import numpy as np

from host.ik import forward_kinematics_from_servos
from host.simulation.actuator import Response, Servo
from host.simulation.assembly import assembly
from host.simulation.loads import budget, shoulder_load, springs
from host.simulation.scene import geometry

DT = 1 / 240
G = 9.80665
UNIT = G / 100


@contextmanager
def world():
    import pybullet as p
    from pybullet_utils.bullet_client import BulletClient

    b = BulletClient(p.DIRECT)
    if b._client < 0:
        raise RuntimeError("Brak połączenia PyBullet")
    try:
        b.setGravity(0, 0, -G)
        b.setTimeStep(DT)
        b.setPhysicsEngineParameter(numSolverIterations=80)
        yield b
    finally:
        b.disconnect()


def link_data(rows, lengths, cfg):
    """Approximate each component by a box, then shift its inertia to the link COM."""
    parts = assembly([90, 0, 0, 90, 90, 90], cfg)[0]
    dims = {k: np.ptp(tri.reshape(-1, 3), axis=0) * 0.001 for k, tri in parts.items()}
    dims.update(klocek=np.array([0.075, 0.025, 0.015]), pret=np.array([0.25, 0.006, 0.006]))
    for i, origin in enumerate([0, lengths[0], sum(lengths[:2])]):
        items = [
            (m * 0.001, x * 0.001 - origin, dims.get(k, np.array([0.04, 0.02, 0.036])))
            for k, (m, x, g) in rows.items()
            if g == i
        ]
        mass = sum(m for m, _, _ in items)
        com = sum(m * x for m, x, _ in items) / mass
        inertia = np.zeros(3)
        for m, x, size in items:
            inertia += m * ((size @ size - size**2) / 12 + np.array([0, 1, 1]) * (x - com) ** 2)
        yield mass, com, inertia.tolist()


def check(**args):
    for k, x in args.items():
        if not math.isfinite(x) or x < 0:
            raise ValueError(f"Niepoprawna wartość: {k}")


def play_operator(output, command, backlash_deg):
    """Hysteresis band centred on the input. The output holds until a flank engages."""
    half = math.radians(backlash_deg) / 2
    return np.clip(output, command - half, command + half)


def chain(b, links, lengths, shapes=(-1, -1, -1)):
    """Ramię, przedramię i narzędzie w płaszczyźnie barku, bez własnych silników."""
    ident = [0, 0, 0, 1]
    robot = b.createMultiBody(
        baseMass=0,
        linkMasses=[m for m, _, _ in links],
        linkCollisionShapeIndices=[-1] * 3,
        linkVisualShapeIndices=list(shapes),
        linkPositions=[[0, 0, 0], [lengths[0], 0, 0], [lengths[1], 0, 0]],
        linkOrientations=[ident] * 3,
        linkInertialFramePositions=[[x, 0, 0] for _, x, _ in links],
        linkInertialFrameOrientations=[ident] * 3,
        linkParentIndices=[0, 1, 2],
        linkJointTypes=[b.JOINT_REVOLUTE] * 3,
        linkJointAxis=[[0, -1, 0]] * 3,
    )
    for i, (_, _, inertia) in enumerate(links):
        b.changeDynamics(robot, i, localInertiaDiagonal=inertia)
        b.setJointMotorControl2(robot, i, b.VELOCITY_CONTROL, force=0)
    return robot


def arm(
    q,
    cfg,
    limit=2.2,
    compensate=True,
    *,
    target=None,
    payload=18,
    speed=2,
    acceleration=8,
    delay_ms=0,
    backlash_deg=0,
    lag_ms=0,
    deadband_deg=0,
    record=None,
):
    check(
        limit=limit,
        payload=payload,
        speed=speed,
        acceleration=acceleration,
        delay_ms=delay_ms,
        backlash_deg=backlash_deg,
        lag_ms=lag_ms,
        deadband_deg=deadband_deg,
    )
    response = Response(lag_s=lag_ms / 1000, deadband_deg=deadband_deg)
    if delay_ms > 2000 or backlash_deg > 30:
        raise ValueError("Poza zakresem modelu napędu")
    if target is not None and (
        len(target) != 6 or not all(j.min_deg <= v <= j.max_deg for j, v in zip(cfg.joints, target))
    ):
        raise ValueError("Pozycja poza zakresem")
    goal = forward_kinematics_from_servos(q if target is None else target, cfg.kinematics)
    desired = np.radians([goal.theta1_deg, goal.theta2_deg, goal.theta3_deg])
    pose = forward_kinematics_from_servos(q, cfg.kinematics)
    angles = np.radians([pose.theta1_deg, pose.theta2_deg, pose.theta3_deg])
    lengths = np.array([cfg.kinematics.l1_mm, cfg.kinematics.l2_mm, cfg.kinematics.l_tool_mm]) * 0.001
    rows, moments = budget(masses={"klocek": payload}, tool=cfg.tool)
    links = list(link_data(rows, lengths, cfg))
    speed = np.minimum(speed, np.radians(cfg.firmware.max_speed_deg_s[1:4]))
    with world() as b:
        shapes = [-1] * 3
        if record:
            # One local visual mesh per moving link. Dynamics still use lumped masses.
            rest = assembly([90, 0, 0, 90, 90, q[5]], cfg)[0]
            base = cfg.kinematics.z_base_mm * 0.001
            for i, origin in enumerate([0, lengths[0], sum(lengths[:2])]):
                keys = [name for name, (_, _, group) in rows.items() if group == i and name in rest]
                points = np.concatenate([rest[k] for k in keys]).reshape(-1, 3) * 0.001 - [origin, 0, base]
                shapes[i] = b.createVisualShape(
                    b.GEOM_MESH,
                    vertices=points.tolist(),
                    indices=list(range(len(points))),
                    rgbaColor=[TEAL, STEEL, TEAL][i],
                )
            fixed = [v for k, v in rest.items() if k.startswith(("podstawa", "obrotnica", "wspornik"))]
            points = np.concatenate(fixed).reshape(-1, 3) * 0.001 - [0, 0, base]
            pedestal = b.createVisualShape(
                b.GEOM_MESH, vertices=points.tolist(), indices=list(range(len(points))), rgbaColor=STEEL
            )
            b.createMultiBody(baseVisualShapeIndex=pedestal)
        robot = chain(b, links, lengths, shapes)
        for i in range(3):
            b.resetJointState(robot, i, angles[i])
        gravity = b.calculateInverseDynamics(robot, angles.tolist(), [0] * 3, [0] * 3)[0]
        expected, net = shoulder_load(moments, np.degrees(np.cumsum(angles)), cfg.springs)
        reference = angles.copy()
        actuator = Servo(response, np.degrees(angles))
        demand = np.zeros(3)
        peak = actual = peak_speed = peak_accel = saturated = 0
        for step in range(480):
            states = b.getJointStates(robot, [0, 1, 2])
            pos, vel = np.array([s[:2] for s in states]).T
            if step * DT >= delay_ms / 1000:
                reference = play_operator(
                    reference, np.radians(actuator.step(np.degrees(desired), DT)), backlash_deg
                )
            accel = np.clip(100 * (reference - pos) - 18 * vel, -acceleration, acceleration)
            accel = np.clip(
                np.clip(accel, (-speed - vel) / DT, (speed - vel) / DT), -acceleration, acceleration
            )
            tau = np.array(b.calculateInverseDynamics(robot, pos.tolist(), vel.tolist(), accel.tolist()))
            spring = springs(math.degrees(pos[0]), cfg.springs)[1] * UNIT if compensate else 0
            tau[0] -= spring
            demand = np.maximum(demand, np.abs(tau))
            peak = max(peak, abs(tau[0]))
            torque = np.clip(tau, -limit, limit)
            actual = max(actual, abs(torque[0]))
            saturated += int(np.any(np.abs(tau) > limit))
            torque[0] += spring
            b.setJointMotorControlArray(robot, [0, 1, 2], b.TORQUE_CONTROL, forces=torque.tolist())
            b.stepSimulation()
            states = b.getJointStates(robot, [0, 1, 2])
            pos, newvel = np.array([s[:2] for s in states]).T
            peak_speed = max(peak_speed, float(np.max(np.abs(newvel))))
            peak_accel = max(peak_accel, float(np.max(np.abs(newvel - vel))) / DT)
            if record and step % 10 == 9:
                record(
                    b, step, [0.14, 0, 0.085], 0.78, (float(np.degrees(pos[0])), float(torque[0] - spring))
                )
        return dict(
            lokiec_Nm=float(demand[1]),
            nadgarstek_Nm=float(demand[2]),
            odchylka_zadania_deg=float(np.max(np.abs(np.degrees(desired - reference)))),
            roznica_Nm=abs(expected * UNIT - gravity),
            silnik_Nm=float(actual),
            predkosc_rad_s=peak_speed,
            przyspieszenie_rad_s2=peak_accel,
            nasycenie_s=saturated * DT,
            analitycznie_Nm=expected * UNIT,
            bullet_Nm=gravity,
            po_sprezynie_Nm=(net if compensate else expected) * UNIT,
            szczyt_Nm=float(peak),
            blad_stopnie=float(np.degrees(np.linalg.norm(pos - desired))),
        )


TEAL = [0.04, 0.68, 0.59, 1]
STEEL = [0.49, 0.62, 0.75, 1]
WOOD = [0.91, 0.56, 0.22, 1]
DARK = [0.12, 0.18, 0.24, 1]


def visual(b, size, color, offset=(0, 0, 0)):
    return b.createVisualShape(
        b.GEOM_BOX, halfExtents=(np.array(size) / 2).tolist(), rgbaColor=color, visualFramePosition=offset
    )


def box(b, xyz, size, mass=0, mu=0.55, color=WOOD):
    shape = b.createCollisionShape(b.GEOM_BOX, halfExtents=(np.array(size) / 2).tolist())
    body = b.createMultiBody(mass, shape, visual(b, size, color), basePosition=xyz)
    b.changeDynamics(body, -1, lateralFriction=math.sqrt(mu), restitution=0.02, linearDamping=0)
    return body


def grip(mu=0.6, acceleration=4, *, normal=0.6, mass=18, record=None, profile=None):
    """In the accelerating gripper frame the block experiences -m*a along X."""
    check(mu=mu, acceleration=acceleration, normal=normal, mass=mass)
    if mass == 0:
        raise ValueError("Masa musi być dodatnia")
    kg = mass * 0.001
    with world() as b:
        box(b, [0, 0, -0.01], [1, 1, 0.02], color=DARK)
        block = box(b, [0, 0, 0.1], [0.075, 0.025, 0.015], kg, mu)
        size = [0.035, 0.010, 0.030]
        shape = b.createCollisionShape(b.GEOM_BOX, halfExtents=(np.array(size) / 2).tolist())
        pad = visual(b, size, TEAL)
        zero = [[0, 0, 0]] * 2
        ident = [[0, 0, 0, 1]] * 2
        jaws = b.createMultiBody(
            baseMass=0,
            linkMasses=[0.02] * 2,
            linkCollisionShapeIndices=[shape] * 2,
            linkVisualShapeIndices=[pad] * 2,
            linkPositions=[[0, -0.0175, 0.1], [0, 0.0175, 0.1]],
            linkOrientations=ident,
            linkInertialFramePositions=zero,
            linkInertialFrameOrientations=ident,
            linkParentIndices=[0, 0],
            linkJointTypes=[b.JOINT_PRISMATIC] * 2,
            linkJointAxis=[[0, 1, 0], [0, -1, 0]],
        )
        for i in range(2):
            b.changeDynamics(jaws, i, lateralFriction=math.sqrt(mu))
            b.setJointMotorControl2(jaws, i, b.VELOCITY_CONTROL, force=0)
        slip = 0
        lost = None
        min_margin = math.inf
        peak_a = 0.0
        for step in range(240 if profile is None else len(profile)):
            a = acceleration if 60 <= step < 84 else -acceleration if 156 <= step < 180 else 0
            at = b.getBasePositionAndOrientation(block)[0]
            ax, ay, az, gap = (a, 0.0, 0.0, 25.0) if profile is None else profile[step]
            peak_a = max(peak_a, math.sqrt(ax**2 + ay**2 + az**2))
            squeezing = gap <= 25.01
            # Equal pad preload plus lateral load redistribution.
            required = kg * math.hypot(ax, G + az)
            available = 2 * mu * normal if squeezing and kg * abs(ay) <= 2 * normal else 0.0
            min_margin = min(min_margin, available - required)
            b.applyExternalForce(block, -1, [-kg * ax, -kg * ay, -kg * az], at, b.WORLD_FRAME)
            for i in range(2):
                # Limit travel after release of the block.
                if not squeezing:
                    b.setJointMotorControl2(
                        jaws, i, b.POSITION_CONTROL, targetPosition=(25 - gap) * 0.0005, force=2
                    )
                elif b.getJointState(jaws, i)[0] >= 0.010:
                    b.resetJointState(jaws, i, 0.010, 0)
                else:
                    b.setJointMotorControl2(jaws, i, b.TORQUE_CONTROL, force=normal)
            b.stepSimulation()
            at = b.getBasePositionAndOrientation(block)[0]
            slip = max(slip, math.dist(at, [0, 0, 0.1]) * 1000)
            contact = all(bool(b.getContactPoints(block, jaws, linkIndexB=i)) for i in range(2))
            if lost is None and (abs(at[2] - 0.1) > 0.0225 or abs(at[0]) > 0.055):
                lost = (step + 1) * DT
            if record and step % 10 == 9:
                record(
                    b,
                    step,
                    [0, 0, 0.064],
                    0.24,
                    (slip, a if profile is None else math.sqrt(ax**2 + ay**2 + az**2)),
                )
        return dict(
            poslizg_mm=slip,
            kontakt=contact,
            utrata_s=lost,
            zapas_N=min_margin,
            szczyt_a=peak_a,
            prog_m_s2=math.sqrt(max(0, (2 * mu * normal / kg) ** 2 - G**2)),
        )


def tower(force=3, levels=9, *, mu=0.55, record=None, direction=0):
    check(force=force, mu=mu, direction=direction)
    angle = math.radians(direction)
    vector = np.array([math.cos(angle), math.sin(angle), 0]) * force
    if type(levels) is not int or not 2 <= levels <= 18:
        raise ValueError("Wymagane 2–18 pięter")
    with world() as b:
        box(b, [0, 0, -0.01], [1.6, 1.6, 0.02], mu=mu, color=DARK)
        blocks = []
        for i in range(levels):
            for j in (-1, 0, 1):
                xy = [0, j * 0.0252]
                size = [0.075, 0.025]
                if i % 2:
                    xy.reverse()
                    size.reverse()
                blocks.append(
                    box(
                        b,
                        xy + [(i + 0.5) * 0.0151],
                        size + [0.015],
                        0.018,
                        mu,
                        WOOD if i % 2 else [1, 0.75, 0.45, 1],
                    )
                )
        origins = [b.getBasePositionAndOrientation(o)[0] for o in blocks]
        drift = tilt = 0.0
        for step in range(480):
            if 120 <= step < 168:
                pushed = blocks[-3 * max(1, levels // 3) :]
                for obj in pushed:
                    at = b.getBasePositionAndOrientation(obj)[0]
                    b.applyExternalForce(obj, -1, (vector / len(pushed)).tolist(), at, b.WORLD_FRAME)
            b.stepSimulation()
            if step % 10 == 9:
                states = [b.getBasePositionAndOrientation(o) for o in blocks]
                heights = [p[2] for p, _ in states]
                drift = max(
                    drift, max(math.dist(p[:2], base[:2]) * 1000 for (p, _), base in zip(states, origins))
                )
                tilt = max(
                    tilt,
                    max(
                        math.degrees(math.acos(max(-1, min(1, b.getMatrixFromQuaternion(rot)[8]))))
                        for _, rot in states
                    ),
                )
                fallen = sum(z < (i // 3 + 0.5) * 0.015 - 0.02 for i, z in enumerate(heights))
                if record:
                    record(
                        b,
                        step,
                        [0, 0, 0.007 * levels],
                        max(0.33, 0.034 * levels),
                        (fallen, len(b.getContactPoints())),
                    )
        return dict(
            przesuniecie_mm=drift,
            przechyl_deg=tilt,
            spadlo=fallen,
            wysokosc_mm=1000 * max(heights),
            impuls_Ns=force * 48 * DT,
        )


def transport(q, target, cfg, mu=0.6, normal=0.6, mass=18, seconds=2, record=None):
    """Translate a horizontal pad fixture with the TCP, starting with a 25 mm block."""
    from .trajectory import check_pose, segment

    check_pose(cfg, q)
    check_pose(cfg, target)
    if not 0.25 <= seconds <= 6:
        raise ValueError("Czas od 0,25 do 6 s")
    g = cfg.gripper

    def gap(row):
        return float(np.clip(g.w_center + (row[5] - 90) * g.mm_per_deg * g.direction, g.w_min, g.w_max))

    if gap(q) > 25.01:
        raise ValueError("Przed próbą ustaw rozwarcie chwytaka na 25 mm lub mniej.")
    poses = [q] * 60 + [row for row, _ in segment(cfg, q, target, seconds, DT)] + [target] * 60
    if len(poses) > 2400:
        raise ValueError("Ruch dłuższy niż 10 s. Wybierz bliższy cel.")
    xyz = np.array([geometry(row, cfg)[0][-1] for row in poses]) * 0.001
    acc = np.gradient(np.gradient(xyz, DT, axis=0), DT, axis=0)
    profile = [(*a, gap(row)) for a, row in zip(acc, poses)]
    return grip(mu, normal=normal, mass=mass, profile=profile, record=record)


def stability(force=1.5, levels=9, mu=0.55, record=None):
    """Run independent worlds. Render only the last push to bound memory."""
    trials = []
    for angle in (0, 90, 180, 270):
        trials.append(tower(force, levels, mu=mu, direction=angle, record=record if angle == 270 else None))
    result = dict(trials[-1])
    for angle, trial in zip((0, 90, 180, 270), trials):
        result[f"spadlo_{angle}"] = trial["spadlo"]
    result["zaliczone"] = sum(
        t["spadlo"] == 0 and t["przesuniecie_mm"] <= 5 and t["przechyl_deg"] <= 10 for t in trials
    )
    result["max_dryf"] = max(t["przesuniecie_mm"] for t in trials)
    result["max_kat"] = max(t["przechyl_deg"] for t in trials)
    return result

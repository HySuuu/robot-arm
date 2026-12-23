"""Moment napędów pięciu osi z równań Newtona–Eulera dla pełnych brył. Bez Qt i PyBullet."""

import numpy as np

from host.simulation.inertia import BLOCK, GRIP, cuboid

G = 9.80665


def joints(cfg, q):
    """Kąty mechanizmu [rad]: podstawa, bark, łokieć, nadgarstek (względne) i obrót chwytaka."""
    k = cfg.kinematics
    zero = np.array([90, k.shoulder_zero_deg, k.elbow_zero_deg, k.wrist_zero_deg, 90])
    return np.radians((np.asarray(q, float)[:, :5] - zero) * signs(cfg))


def signs(cfg):
    k = cfg.kinematics
    return np.array([1, k.shoulder_sign, k.elbow_sign, k.wrist_sign, 1])


def apply(matrix, vector):
    return np.einsum("nij,...j->ni", matrix, vector) if np.ndim(vector) == 1 else np.einsum(
        "nij,nj->ni", matrix, vector
    )


def turn(axis, angle):
    """Macierze obrotu wokół osi X (0), Y (1) lub Z (2)."""
    c, s = np.cos(angle), np.sin(angle)
    result = np.zeros((len(angle), 3, 3))
    a, b = (axis + 1) % 3, (axis + 2) % 3
    result[:, axis, axis] = 1
    result[:, a, a] = result[:, b, b] = c
    result[:, a, b], result[:, b, a] = -s, s
    return result


def inverse_dynamics(cfg, angles, speed, accel, bodies, load=0.0):
    """Momenty [N·m] potrzebne do zadanego ruchu, N × 5. Kąty mechanizmu w radianach.

    load: masa ładunku w chwytaku [kg], jedna lub osobna dla każdej próbki.
    """
    angles, speed, accel = (np.asarray(v, float) for v in (angles, speed, accel))
    n = len(angles)
    k = cfg.kinematics
    offsets = np.array([[0, 0, k.z_base_mm], [0, 0, 0], [k.l1_mm, 0, 0], [k.l2_mm, 0, 0], [0, 0, 0]]) * 1e-3
    local = ((2, 1), (1, -1), (1, -1), (1, -1), (0, 1))  # oś obrotu i jej zwrot
    held = np.broadcast_to(np.asarray(load, float), (n,))
    tip = np.array([k.l_tool_mm * 1e-3 - GRIP, 0, 0])
    items = [*((i, np.full(n, b.mass), b.center, b.inertia[None] * np.ones((n, 1, 1))) for i, b in enumerate(bodies))]
    items.append((4, held, tip, cuboid(1.0, BLOCK) * held[:, None, None]))

    frame = np.broadcast_to(np.eye(3), (n, 3, 3))
    origin, omega, alpha = (np.zeros((n, 3)) for _ in range(3))
    acc = np.tile([0, 0, G], (n, 1)).astype(float)  # grawitacja jako przyspieszenie podstawy
    state = []
    for i, (axis, sense) in enumerate(local):
        r = apply(frame, offsets[i])
        origin = origin + r
        acc = acc + np.cross(alpha, r) + np.cross(omega, np.cross(omega, r))
        line = sense * frame[:, :, axis]
        rate = line * speed[:, i, None]
        alpha = alpha + line * accel[:, i, None] + np.cross(omega, rate)
        omega = omega + rate
        frame = frame @ turn(axis, sense * angles[:, i])
        state.append((origin, line, frame, omega, alpha, acc))
    torque = np.zeros((n, 5))
    for i, mass, center, inertia in items:
        start, _, axes, w, a, base = state[i]
        r = apply(axes, center)
        point = start + r
        force = mass[:, None] * (base + np.cross(a, r) + np.cross(w, np.cross(w, r)))
        world = axes @ inertia @ axes.transpose(0, 2, 1)
        spin = apply(world, a) + np.cross(w, apply(world, w))
        for j in range(i + 1):
            pivot, line = state[j][:2]
            torque[:, j] += np.einsum("ij,ij->i", line, np.cross(point - pivot, force) + spin)
    return torque


SMOOTH = np.radians(1)  # rad/s


def friction(drives, speed):
    """Tarcie suche i lepkie [N·m]. Poniżej ok. 1°/s tarcie suche maleje do zera."""
    n = np.shape(speed)[1]
    return np.array(drives.coulomb_nm[:n]) * np.tanh(speed / SMOOTH), np.array(drives.viscous_nm_s[:n]) * speed


def carried(cfg, q, width, tolerance=1.0):
    """Maska próbek z klockiem: od zamknięcia szczęk na szerokości do ich otwarcia."""
    g = cfg.gripper
    gap = np.clip(g.w_center + (np.asarray(q, float)[:, 5] - 90) * g.mm_per_deg * g.direction, g.w_min, g.w_max)
    opened = gap > width + tolerance
    seen = np.maximum.accumulate(opened)  # szczęki zamknięte od początku nie mogły niczego chwycić
    return seen & ~opened

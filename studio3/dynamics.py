"""Offline inverse dynamics: R2 point masses or full bodies with optional drive losses."""

import csv
from dataclasses import dataclass
import io
import math

import numpy as np

from host.simulation.inertia import bodies as inertia_bodies
from host.simulation.springs import pair_moment

from .balance import AXES, distribution
from .rigid import carried, friction, inverse_dynamics, joints, signs
from .trajectory import keyframes, prepare

NAMES = ("Podstawa", *AXES)
UNIT = 0.0980665  # N·m w 1 kgf·cm
MODELS = {
    "punktowy": "Masy punktowe R2",
    "bryły": "Pełne bryły",
    "napędy": "Pełne bryły, przekładnie i tarcie",
}


def derivatives(values, dt):
    # The mechanism is stationary before the first and after the last interval.
    v = np.diff(values, axis=0) / dt[:-1, None]
    v = np.pad(v, ((1, 1), (0, 0)))
    a = 2 * np.diff(v, axis=0) / (np.r_[dt[0], dt[:-1]] + dt)[:, None]
    return v[1:], a


def stretch(static, inertial, thresholds, viscous=0.0):
    """Minimum uniform slowdown. Require static feasibility even when forces cancel.

    At time factor k = 1/x the torque is static + viscous x + inertial x².
    """
    if np.any(np.abs(static) > thresholds):
        return None
    factor = 1.0
    for sign in (1, -1):
        room = thresholds - sign * static
        a, b = sign * inertial, sign * np.broadcast_to(viscous, np.shape(static))
        rising = (b > 1e-12) | ((a > 1e-12) & (b >= -1e-12))
        if np.any(rising & (room <= 0)):
            return None
        # First positive root of a x² + b x = room. No root means the limit is never reached.
        square = b * b + 4 * a * room
        bottom = b + np.sqrt(np.maximum(square, 0))
        real = (square >= 0) & (bottom > 1e-12) & (room > 0)
        factor = max(factor, np.max(bottom[real] / (2 * room[real]), initial=0))
    return float(factor)


@dataclass
class Study:
    q: np.ndarray
    dt: np.ndarray
    speed: np.ndarray
    acceleration: np.ndarray
    static: np.ndarray
    inertia: np.ndarray
    thresholds: np.ndarray
    payload: float
    load: np.ndarray  # masa w chwytaku dla każdej próbki [g]
    dry: np.ndarray  # tarcie suche, nie zależy od spowolnienia
    viscous: np.ndarray

    @property
    def factor(self):
        return stretch(self.static + self.dry, self.inertia, self.thresholds, self.viscous)

    def series(self, factor=1.0):
        if not math.isfinite(factor) or factor < 1:
            raise ValueError("Dozwolone jest wyłącznie spowolnienie")
        return np.r_[0, np.cumsum(self.dt[:-1])] * factor, (
            self.static + self.dry + self.viscous / factor + self.inertia / factor**2
        )

    def csv(self, factor=1.0):
        times, total = self.series(factor)
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";")
        writer.writerow(
            [
                "time_s",
                "dt_s",
                "payload_g",
                "factor",
                *[
                    f"{label}_{i}"
                    for label, n in (
                        ("angle_deg", 6),
                        ("speed_deg_s", 6),
                        ("accel_deg_s2", 6),
                        ("static_kgf_cm", 4),
                        ("inertia_kgf_cm", 4),
                        ("total_kgf_cm", 4),
                        ("limit_kgf_cm", 4),
                        ("friction_kgf_cm", 4),
                    )
                    for i in range(n)
                ],
                "load_g",
            ]
        )
        for i, t in enumerate(times):
            writer.writerow(
                [
                    t,
                    self.dt[i] * factor,
                    self.payload,
                    factor,
                    *self.q[i],
                    *(self.speed[i] / factor),
                    *(self.acceleration[i] / factor**2),
                    *self.static[i],
                    *(self.inertia[i] / factor**2),
                    *total[i],
                    *self.thresholds,
                    *(self.dry[i] + self.viscous[i] / factor),
                    self.load[i],
                ]
            )
        return out.getvalue()


def points(cfg, q, dt, load, cancel=lambda: False):
    """Statyka i bezwładność [kgf·cm] osi 0–3 dla mas punktowych R2."""
    k = cfg.kinematics
    yaw = np.radians(q[:, 0] - 90)
    radial = np.column_stack([np.cos(yaw), np.sin(yaw), np.zeros(len(q))])
    side = np.column_stack([-np.sin(yaw), np.cos(yaw), np.zeros(len(q))])
    angles = np.cumsum(
        (q[:, 1:4] - [k.shoulder_zero_deg, k.elbow_zero_deg, k.wrist_zero_deg])
        * [k.shoulder_sign, k.elbow_sign, k.wrist_sign],
        axis=1,
    )
    pitch = np.radians(angles)
    unit = radial[:, None, :] * np.cos(pitch)[:, :, None]
    unit[:, :, 2] = np.sin(pitch)
    origins = np.zeros_like(unit)
    origins[:, 0, 2] = k.z_base_mm
    origins[:, 1] = origins[:, 0] + unit[:, 0] * k.l1_mm
    origins[:, 2] = origins[:, 1] + unit[:, 1] * k.l2_mm
    static = np.zeros((len(q), 4))
    inertia = np.zeros_like(static)
    static[:, 1] = -pair_moment(angles[:, 0], cfg.springs)
    masses, offsets, groups = distribution(cfg.tool)
    lengths = [0, k.l1_mm, k.l1_mm + k.l2_mm]
    for m, x, g in [*zip(masses, offsets, groups), (load, lengths[2] + k.l_tool_mm - 6, 2)]:
        if cancel():
            raise InterruptedError("Anulowano")
        if not np.any(m):
            continue
        j = int(g)
        p = origins[:, j] + unit[:, j] * (x - lengths[j])
        _, a = derivatives(p, dt)
        ar = (a * radial).sum(axis=1)
        at = (a * side).sum(axis=1)
        weight = m / 10000
        inertia[:, 0] += weight * (p * radial).sum(axis=1) * at / 9806.65
        for axis in range(j + 1):
            delta = p - origins[:, axis]
            r = (delta * radial).sum(axis=1)
            static[:, axis + 1] += weight * r
            inertia[:, axis + 1] += weight * (r * a[:, 2] - delta[:, 2] * ar) / 9806.65
    return static, inertia


def solids(cfg, q, velocity, accel, load, drives):
    """Statyka, bezwładność i tarcie [kgf·cm] osi 0–3 dla pełnych brył."""
    direction = np.radians(signs(cfg))
    # Prędkość w chwili próbki to średnia odcinków przed nią i po niej.
    middle = (velocity + np.pad(velocity, ((1, 0), (0, 0)))[:-1]) / 2
    angles, speed, change = joints(cfg, q), middle[:, :5] * direction, accel[:, :5] * direction
    bodies = inertia_bodies(cfg)
    mass = load * 0.001
    rest = inverse_dynamics(cfg, angles, 0 * speed, 0 * speed, bodies, mass)
    moving = inverse_dynamics(cfg, angles, speed, change, bodies, mass) - rest
    dry = viscous = np.zeros_like(rest)
    if drives:
        moving = moving + np.array(cfg.drives.armature_kg_m2) * change
        dry, viscous = friction(cfg.drives, speed)
    rest, moving, dry, viscous = (v[:, :4] / UNIT for v in (rest, moving, dry, viscous))
    rest[:, 1] -= pair_moment(np.degrees(angles[:, 1]), cfg.springs)
    return rest, moving, dry, viscous


def study(
    cfg,
    start,
    rows,
    times,
    payload=18,
    limits=(5, 10, 10, 5),
    cancel=lambda: False,
    *,
    model="punktowy",
    width=None,
):
    """model: jeden z MODELS. width: szerokość klocka [mm], gdy ładunek ma pojawić się po chwycie."""
    if not rows or len(rows) != len(times) or any(not math.isfinite(t) or t < 0 for t in times):
        raise ValueError("Dodaj pozycje i popraw czasy sekwencji")

    def poses():
        for sample in keyframes(cfg, start, rows, times):
            if cancel():
                raise InterruptedError("Anulowano")
            yield sample

    approach, frames = prepare(cfg, start, poses())
    samples = approach + frames
    q = np.array([pose for pose, _ in samples], float)
    dt = np.array([d for _, d in samples])
    return assess(cfg, q, dt, payload, limits, cancel, model=model, width=width)


def assess(
    cfg, q, dt, payload=18, limits=(5, 10, 10, 5), cancel=lambda: False, *, model="punktowy", width=None
):
    """Momenty dla gotowych próbek. dt[i] to czas od próbki i do następnej."""
    if (
        len(limits) != 4
        or not all(math.isfinite(x) and x > 0 for x in limits)
        or not math.isfinite(payload)
        or payload < 0
        or model not in MODELS
        or (width is not None and not 0 < width <= cfg.gripper.w_max)
    ):
        raise ValueError("Niepoprawne progi, masa lub model")
    velocity, accel = derivatives(q, dt)
    load = np.full(len(q), float(payload)) if width is None else payload * carried(cfg, q, width)
    if model != "punktowy":
        parts = solids(cfg, q, velocity, accel, load, model == "napędy")
        return Study(q, dt, velocity, accel, *parts[:2], np.array(limits), payload, load, *parts[2:])
    static, inertia = points(cfg, q, dt, load, cancel)
    rest = np.zeros_like(static)
    return Study(q, dt, velocity, accel, static, inertia, np.array(limits), payload, load, rest, rest)

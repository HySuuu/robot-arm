"""Offline inverse dynamics of point masses on the three R2 links."""

import csv
from dataclasses import dataclass
import io
import math

import numpy as np

from host.simulation.loads import springs

from .balance import AXES, distribution
from .trajectory import keyframes, prepare

NAMES = ("Podstawa", *AXES)


def derivatives(values, dt):
    # The mechanism is stationary before the first and after the last interval.
    v = np.diff(values, axis=0) / dt[:-1, None]
    v = np.pad(v, ((1, 1), (0, 0)))
    a = 2 * np.diff(v, axis=0) / (np.r_[dt[0], dt[:-1]] + dt)[:, None]
    return v[1:], a


def stretch(static, inertial, thresholds):
    """Minimum uniform slowdown. Require static feasibility even when forces cancel."""
    if np.any(np.abs(static) > thresholds):
        return None
    room = thresholds - np.sign(inertial) * static
    moving = np.abs(inertial) > 1e-12
    if np.any(moving & (room <= 0)):
        return None
    return math.sqrt(max(1.0, np.max(np.abs(inertial[moving]) / room[moving], initial=0)))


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

    @property
    def factor(self):
        return stretch(self.static, self.inertia, self.thresholds)

    def series(self, factor=1.0):
        if not math.isfinite(factor) or factor < 1:
            raise ValueError("Dozwolone jest wyłącznie spowolnienie")
        return np.r_[0, np.cumsum(self.dt[:-1])] * factor, self.static + self.inertia / factor**2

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
                    )
                    for i in range(n)
                ],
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
                ]
            )
        return out.getvalue()


def study(cfg, start, rows, times, payload=18, limits=(5, 10, 10, 5)):
    if not rows or len(rows) != len(times) or any(not math.isfinite(t) or t < 0 for t in times):
        raise ValueError("Dodaj pozycje i popraw czasy sekwencji")
    if (
        len(limits) != 4
        or not all(math.isfinite(x) and x > 0 for x in limits)
        or not math.isfinite(payload)
        or payload < 0
    ):
        raise ValueError("Niepoprawne progi lub masa")
    approach, frames = prepare(cfg, start, keyframes(cfg, start, rows, times))
    samples = approach + frames
    q = np.array([pose for pose, _ in samples], float)
    dt = np.array([d for _, d in samples])
    velocity, accel = derivatives(q, dt)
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
    static[:, 1] = [-springs(a)[1] for a in angles[:, 0]]
    masses, offsets, groups = distribution()
    lengths = [0, k.l1_mm, k.l1_mm + k.l2_mm]
    for m, x, g in [*zip(masses, offsets, groups), (payload, lengths[2] + k.l_tool_mm - 6, 2)]:
        if not m:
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
    return Study(q, dt, velocity, accel, static, inertia, np.array(limits), payload)

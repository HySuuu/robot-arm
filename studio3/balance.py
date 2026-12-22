"""Static R2 scenario in g, mm and kgf cm. Never commands the controller."""

from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np

from host.ik import forward_kinematics_from_servos
from host.simulation.loads import budget, springs
from host.simulation.scene import geometry
from host.vision.platform import HEIGHT, LEFT, TOP, WIDTH

from .planner import Planner

AXES = ("Bark", "Łokieć", "Nadgarstek")
EDGES = ("Tył", "Przód", "Prawa", "Lewa")
PLATE = WIDTH * HEIGHT * 7 * 0.00785


@dataclass(frozen=True)
class Settings:
    payload: float = 18
    plate: float = round(PLATE, 1)
    base: float = 400
    limits: tuple = (10.0, 10.0, 5.0)
    z: float = 7.5
    inset: float = 0

    def __post_init__(self):
        if (
            len(self.limits) != 3
            or not all(
                math.isfinite(v) and v >= 0
                for v in (self.payload, self.plate, self.base, *self.limits, self.z, self.inset)
            )
            or min(self.plate, *self.limits) <= 0
            or self.inset * 2 >= min(WIDTH, HEIGHT)
        ):
            raise ValueError("Niepoprawne parametry statyki")


@lru_cache(maxsize=1)
def distribution():
    rows = budget(masses={"klocek": 0})[0]
    return np.array(list(rows.values())).T


def distances(point, inset):
    x, y = point[:2]
    return np.array([x - LEFT, LEFT + WIDTH - x, y - (TOP - HEIGHT), TOP - y]) - inset


def interval(offset, slope, limits, edges, arms):
    """Intersection of signed moment bands and four support half-planes."""
    lo, hi = 0.0, math.inf
    for b, a in [*zip(limits - offset, -slope), *zip(limits + offset, slope), *zip(edges, arms)]:
        if abs(a) < 1e-10:
            if b < 0:
                return None
        elif a > 0:
            lo = max(lo, -b / a)
        else:
            hi = min(hi, -b / a)
    if lo > hi:
        return None
    return [float(lo), float(hi) if math.isfinite(hi) else None]


def analyze(cfg, q, s):
    k = cfg.kinematics
    pose = forward_kinematics_from_servos(q, k)
    angles = np.radians([pose.theta1_deg, pose.theta1_deg + pose.theta2_deg, pose.gripper_pitch_deg])
    yaw = math.radians(q[0] - 90)
    radial = np.array([math.cos(yaw), math.sin(yaw), 0])
    directions = np.outer(np.cos(angles), radial)
    directions[:, 2] = np.sin(angles)
    _, shoulder, elbow, wrist, tip = geometry(q, cfg)[0]
    origins = np.array([shoulder, elbow, wrist])
    masses, x, groups = distribution()
    g = groups.astype(int)
    local = x - np.array([0, k.l1_mm, k.l1_mm + k.l2_mm])[g]
    centers = origins[g] + directions[g] * local[:, None]
    load = tip - 6 * directions[2]
    empty = np.array(
        [np.sum(masses[g >= i] * ((centers[g >= i] - o) @ radial)) / 10000 for i, o in enumerate(origins)]
    )
    empty[0] -= springs(pose.theta1_deg)[1]
    slope = (load - origins) @ radial / 10000
    torque = empty + s.payload * slope
    limits = np.asarray(s.limits)
    ratio = np.abs(torque) / limits
    fixed = s.base * np.array([0, 0, 55.0]) + s.plate * np.array([LEFT + WIDTH / 2, TOP - HEIGHT / 2, -3.5])
    mass = float(masses.sum() + s.base + s.plate)
    moment = masses @ centers + fixed
    center = (moment + s.payload * load) / (mass + s.payload)
    edges = distances(center, s.inset)
    capacity = interval(
        empty, slope, limits, distances(moment / mass, s.inset) * mass, distances(load, s.inset)
    )
    return dict(
        tcp_mm=tip.tolist(),
        torque_kgf_cm=torque.tolist(),
        percent=(100 * ratio).tolist(),
        limiting=AXES[ratio.argmax()],
        center_mm=center.tolist(),
        mass_g=mass + s.payload,
        edge=EDGES[edges.argmin()],
        margin_mm=float(edges.min()),
        restoring_nm=float(edges.min() * (mass + s.payload) * 9.80665e-6),
        interval_g=capacity,
        state="podparcie" if edges.min() <= 0 else "moment" if ratio.max() > 1 else "w zakresie",
    )


def grid(cfg, objects, s, cancel=lambda: False):
    planner = Planner(cfg, objects, margin=0, cancelled=cancel, tooling=True)
    planner.width = 25 if s.payload else None
    for x in range(0, LEFT + WIDTH + 1, 25):
        for y in range(-350, 351, 25):
            if cancel():
                raise InterruptedError("Anulowano")
            row = dict(x=x, y=y, state="IK")
            try:
                q = planner.ik([x, y, s.z], width=25)
            except ValueError:
                yield row
                continue
            if not planner.check(q):
                row["state"] = "kolizja"
            else:
                row.update(analyze(cfg, q, s))
            yield row

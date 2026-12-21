"""Planowanie offline dla pionowego narzędzia. Jednostki: stopnie i mm."""

from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np

from host.ik import forward_kinematics_from_servos
from host.simulation.assembly import assembly, contacts, overlap, rotation
from host.simulation.collision import box_contacts
from host.simulation.hardware_view import cube
from host.simulation.loads import budget, shoulder_load
from host.simulation.scene import geometry
from host.simulation.target import target_plan


def curve(a, b, control=None, kind="line", count=24):
    a, b = np.array(a, float), np.array(b, float)
    if not np.isfinite([a, b]).all() or count < 1:
        raise ValueError("Niepoprawne punkty")
    t = np.linspace(0, 1, count + 1)[:, None]
    if kind == "line":
        return a + t * (b - a)
    c = np.asarray(control, float)
    if kind == "bezier":
        return (1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b
    if kind != "arc":
        raise ValueError(kind)
    u, v = c - a, b - a
    n = np.cross(u, v)
    if np.linalg.norm(n) < 1e-6:
        raise ValueError("Punkty współliniowe")
    n /= np.linalg.norm(n)
    center = a + np.linalg.solve([u, v, n], [u @ u / 2, v @ v / 2, 0])
    x = a - center
    y = np.cross(n, x)
    angle = np.arctan2((b - center) @ y, (b - center) @ x) % (2 * np.pi)
    return center + np.cos(t * angle) * x + np.sin(t * angle) * y


def connect(start, goal, edge, limits, score, tries=240, sampler=None):
    """RRT-Connect z dwoma drzewami i skracaniem zaakceptowanych krawędzi."""
    rng = np.random.default_rng(42)
    start, goal = np.array(start, float), np.array(goal, float)
    if edge(start, goal):
        return [start, goal]
    trees = [[(start, -1)], [(goal, -1)]]

    def grow(tree, target):
        i = min(range(len(tree)), key=lambda k: np.linalg.norm(tree[k][0] - target))
        a = tree[i][0]
        dist = np.linalg.norm(target - a)
        b = target if dist <= 15 else a + (target - a) * 15 / dist
        if not edge(a, b):
            return False
        tree.append((b, i))
        return True

    def trace(tree):
        i = len(tree) - 1
        path = []
        while i >= 0:
            p, i = tree[i]
            path.append(p)
        return path

    for k in range(tries):
        a, b = trees[:: (-1 if k % 2 else 1)]
        if not grow(a, sampler(rng, k) if sampler else rng.uniform(*limits)):
            continue
        p = a[-1][0]
        while grow(b, p):
            if np.array_equal(b[-1][0], p):
                path = trace(trees[0])[::-1] + trace(trees[1])[1:]
                for i in range(len(path) - 3, -1, -1):
                    if i + 2 >= len(path):
                        continue
                    x, y, z = path[i : i + 3]
                    if score(x, z) <= score(x, y) + score(y, z) and edge(x, z):
                        path.pop(i + 1)
                return path
    raise ValueError("Brak trasy w budżecie RRT")


@dataclass(eq=False)
class Cargo:
    box: tuple

    def mesh(self):
        c, r, h = self.box
        return (cube() * 2 * h) @ r.T + c

    def __call__(self, *_):
        return self.mesh()


def cargo(q, cfg, width):
    # Vertical tool; grip plane is 2 mm above the bottom face.
    tip = geometry(q, cfg)[0][-1]
    return Cargo((tip + [0, 0, 5.5], rotation(2, q[0] - q[4]), np.array([75, width, 15]) / 2))


class Planner:
    def __init__(self, cfg, objects=(), margin=5, cancelled=lambda: False, weight=0.5, *, tooling=False):
        if not 0 <= weight <= 5:
            raise ValueError("Waga poza zakresem")
        if not 0 <= margin <= 100:
            raise ValueError("Margines 0–100 mm")
        self.tooling = tooling
        self.hit = None
        self.cfg = cfg
        self.cancelled = cancelled
        self.weight = weight
        self.width = None
        self.detour = False
        self.boxes = [(p, r, h + margin) for p, r, h in (o.box for o in objects)]
        self.moments = budget()[1]
        self.free = lru_cache(12000)(self.check)

    def load(self, q):
        p = forward_kinematics_from_servos(q, self.cfg.kinematics)
        return abs(
            shoulder_load(self.moments, [p.theta1_deg, p.theta1_deg + p.theta2_deg, p.gripper_pitch_deg])[1]
        )

    def check(self, q):
        if self.cancelled():
            raise InterruptedError("Anulowano")
        if len(q) != 6:
            return False
        if any(not j.min_deg <= v <= j.max_deg for v, j in zip(q, self.cfg.joints)):
            return False
        if self.width is not None:
            box = cargo(q, self.cfg, self.width).box
            if box[0][2] < box[2][2] - 0.05 or any(overlap(box, b) for b in self.boxes):
                return False
        parts = assembly(q, self.cfg)[0]
        if contacts(parts):
            return False
        if self.width is not None:
            # Exclude intentional pad contact, check the rest of the arm.
            if any(not name.startswith("szczeka") for name, _ in box_contacts(parts, box)):
                return False
        if self.tooling and self.boxes:
            from .mechanics import inspect_pose

            if hits := inspect_pose(parts, self.boxes):
                self.hit = hits[0]
                return False
        for obstacle in self.boxes:
            # Solid oriented boxes enclose the pads even when the obstacle
            # is fully embedded in a mesh or lies between its triangles.
            for key in ("szczeka_przednia", "szczeka_tylna"):
                if overlap(parts.bounds[key], obstacle):
                    return False
            if box_contacts(parts, obstacle):
                return False
        return True

    def edge(self, a, b):
        spacing = 0.5 if self.boxes else 1.5
        steps = max(1, int(np.ceil(np.max(np.abs(np.subtract(a, b))) / spacing)))
        return all(self.free(tuple(q)) for q in np.linspace(a, b, steps + 1))

    def cost(self, a, b):
        seconds = self.duration(a, b)
        return seconds * (1 + self.weight * max(self.load(q) for q in (a, (a + b) / 2, b)) / 10)

    def duration(self, a, b):
        ratio = float(np.max(np.abs(np.subtract(a, b)) / self.cfg.firmware.max_speed_deg_s))
        return max(0.10, 1.5 * ratio, math.sqrt(6 * ratio * self.cfg.kinematics.simulation_ramp_s))

    def route(self, a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        limits = np.array(self.cfg.joint_limits, float).T.copy()
        if not self.free(tuple(a)) or not self.free(tuple(b)):
            raise ValueError("Kolizja na końcu odcinka")
        if self.edge(a, b):
            return [a, b]
        self.detour = True

        # Guide the first two extensions above the obstacle set when IK permits.
        guides = []
        top = max((center[2] + half[2] for center, _, half in self.boxes), default=0)
        for endpoint in (a, b):
            pos = geometry(endpoint, self.cfg)[0][-1].copy()
            pos[2] = max(pos[2] + 15, top + 22)
            try:
                raised = self.ik(pos, 25, endpoint[4])
                raised[5] = endpoint[5]
                guides.append(raised)
            except ValueError:
                break

        def draw(rng, k):
            if k < len(guides):
                return guides[k]
            # Bias towards raised waypoints, then explore the joint limits.
            q = a + (b - a) * rng.random()
            if k % 4 == 3:
                q[:3] = rng.uniform(*limits[:, :3])
            else:
                q[:3] += rng.uniform([-24, 3, -12], [24, 24, 7])
            q[:3] = np.clip(q[:3], *limits[:, :3])
            kin = self.cfg.kinematics
            pose = forward_kinematics_from_servos(q, kin)
            q[3] = kin.wrist_zero_deg + kin.wrist_sign * (-90 - pose.theta1_deg - pose.theta2_deg)
            return q

        result = connect(a, b, self.edge, limits, self.cost, sampler=draw)
        if not all(self.edge(x, y) for x, y in zip(result, result[1:])):
            raise ValueError("Nieprawidłowy objazd")
        return result

    def ik(self, xyz, width=37, roll=90):
        g = self.cfg.gripper
        if not g.w_min <= width <= g.w_max:
            raise ValueError("Rozwarcie poza zakresem")
        grip = 90 + (width - g.w_center) / (g.direction * g.mm_per_deg)
        return np.array(
            target_plan(
                self.cfg, [*self.cfg.rest_angles[:4], float(roll), float(grip)], list(map(float, xyz)), -90
            )[-1][1:]
        )

    def path(self, points, width=37, roll=90):
        qs = [self.ik(p, width, roll) for p in points]
        if not all(self.edge(a, b) for a, b in zip(qs, qs[1:])):
            raise ValueError("Kolizja trajektorii")
        return qs

    def pick(self, a, b, width=25, roll=90, lift=42):
        a, b = np.array(a, float), np.array(b, float)
        if min(a[2], b[2]) < 2 or not 5 <= lift <= 250:
            raise ValueError("TCP minimum 2 mm nad stołem, podnoszenie 5–250 mm")
        high = max(a[2], b[2]) + lift
        u, v = np.array([*a[:2], high]), np.array([*b[:2], high])
        down = self.path(curve(u, a, count=6), width + 12, roll)
        retreat = self.path(curve(b, v, count=6), width + 12, roll)
        self.width = width
        self.free.cache_clear()
        try:
            up = self.path(curve(a, u, count=6), width, roll)
            drop = self.path(curve(v, b, count=6), width, roll)
            if not self.edge(down[-1], up[0]) or not self.edge(drop[-1], retreat[0]):
                raise ValueError("Kolizja szczęk")
            transfer = self.route(up[-1], drop[0])
            return down + up + transfer[1:-1] + drop + retreat
        finally:
            self.width = None
            self.free.cache_clear()

    def cloud(self, n=7):
        # Rotating the base rotates every moving OBB, while the base stays fixed.
        # Reuse one mesh assembly for all yaw samples of a given pitch configuration.
        axes = [np.linspace(j.min_deg, j.max_deg, n) for j in self.cfg.joints[:4]]
        for b in axes[1]:
            for c in axes[2]:
                for d in axes[3]:
                    if self.cancelled():
                        raise InterruptedError("Anulowano")
                    q = [90, b, c, d, 90, 90]
                    parts, tip, _ = assembly(q, self.cfg)
                    valid = not contacts(parts)
                    load = self.load(q)
                    for a in np.linspace(*self.cfg.joint_limits[0], 2 * n + 1):
                        turn = rotation(2, a - 90)
                        ok = valid
                        for p, r, h in self.boxes:
                            if not ok:
                                break
                            # Rotate the obstacle into the zero-yaw robot frame.
                            box = (turn.T @ p, turn.T @ r, h)
                            for key, bounds in parts.bounds.items():
                                obstacle = (p, r, h) if key.startswith("podstawa") else box
                                if np.any(
                                    np.abs(bounds[0] - obstacle[0])
                                    > np.abs(bounds[1]) @ bounds[2] + np.abs(obstacle[1]) @ h
                                ):
                                    continue
                                if overlap(bounds, obstacle):
                                    ok = False
                                    break
                        yield turn @ tip, load, ok


@dataclass
class Trajectory:
    rows: list
    samples: list
    duration: float
    peak: float
    detour: bool
    xyz: np.ndarray
    width: float | None

    def phase(self, index):
        if self.width is None:
            return "Przejazd"
        n = len(self.rows)
        for end, name in [
            (6, "Podejście"),
            (7, "Chwyt"),
            (13, "Podnoszenie"),
            (n - 14, "Transport"),
            (n - 8, "Opuszczanie"),
            (n - 7, "Zwolnienie"),
            (n - 1, "Odsunięcie"),
        ]:
            if index < end:
                return name
        return "Odłożono"

    def held(self, index, q, cfg):
        if self.width is None:
            return None
        return cargo(
            self.rows[7] if index < 7 else self.rows[-8] if index >= len(self.rows) - 8 else q,
            cfg,
            self.width,
        )


def schedule(p, rows, width=None, *, stop_at_nodes=False):
    """Monotone Hermite spans. Retiming uses derivative bounds of each cubic."""
    q = np.asarray(rows, float)
    if len(q) < 2 or len(q) > 200:
        raise ValueError("Plan wymaga 2–200 pozycji")
    n = len(q)
    delta = np.diff(q, axis=0)
    speed = np.array(p.cfg.firmware.max_speed_deg_s)
    ramp = p.cfg.kinematics.simulation_ramp_s
    dt = np.maximum(0.025, np.max(abs(delta) / speed, axis=1))
    v = delta / dt[:, None]
    slopes = np.zeros_like(q)
    # Zero velocity at sign changes and at grasp/release.
    np.divide(2 * v[1:] * v[:-1], v[1:] + v[:-1], out=slopes[1:-1], where=v[1:] * v[:-1] > 0)
    if stop_at_nodes:
        slopes.fill(0)
    if width is not None:
        slopes[6:8] = 0
        slopes[-8:-6] = 0
        # The loaded RRT edges remain straight in joint space.
        slopes[13 : n - 13] = 0

    def build(smooth):
        m = slopes if smooth else np.zeros_like(slopes)
        left = m[:-1] * dt[:, None]
        right = m[1:] * dt[:, None]
        a = left + right - 2 * delta
        b = 3 * delta - 2 * left - right
        vmax = np.maximum.reduce([abs(left), abs(right), abs(3 * delta - left - right)])
        acc = np.maximum(abs(2 * b), abs(6 * a + 2 * b))
        minimum = np.maximum(vmax / speed, np.sqrt(acc * ramp / speed))
        # Zero tangents split independent sections. Only scale together inside a section.
        times = dt.copy()
        stops = np.flatnonzero(np.all(m == 0, axis=1))
        for lo, hi in zip(stops, stops[1:]):
            times[lo:hi] *= max(1, float(np.max(minimum[lo:hi] / dt[lo:hi, None])))
        result = []
        for i, seconds in enumerate(times):
            # Include every playback point as well as a bound on angular spacing.
            count = max(1, math.ceil(seconds * 30))
            spacing = 0.5 if p.boxes else 1.5
            steps = count * max(1, math.ceil(float(np.max(vmax[i])) / (spacing * count)))

            def evaluate(t, i=i):
                return q[i] + t * (left[i] + t * (b[i] + t * a[i]))

            if width is not None:
                p.width = width if 6 <= i <= n - 8 else None
            if (i == 6 or i == n - 7) and width is not None:
                p.free.cache_clear()
            for t in np.linspace(0, 1, steps + 1):
                if not p.free(tuple(evaluate(t))):
                    return None
            for k in range(count):
                result.append((i, evaluate(k / count).tolist(), float(seconds / count)))
        result.append((n - 1, q[-1].tolist(), 0.0))
        return result

    try:
        samples = build(True) or build(False)
    finally:
        p.width = None
        p.free.cache_clear()
    if not samples:
        raise ValueError("Nie udało się potwierdzić trasy po wygładzeniu")
    xyz = np.array([geometry(row, p.cfg)[0][-1] for _, row, _ in samples])
    return Trajectory(
        q.tolist(),
        samples,
        sum(t for _, _, t in samples),
        max(p.load(row) for _, row, _ in samples),
        p.detour,
        xyz,
        width,
    )

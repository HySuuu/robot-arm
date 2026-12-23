"""Planowanie offline dla pionowego narzędzia. Jednostki: stopnie i mm."""

from dataclasses import dataclass, replace
from functools import lru_cache
import math

import numpy as np

from host import stand
from host.config import BLOCK
from host.config.fitting import servo
from host.config.tools import require
from host.ik import forward_kinematics_from_servos
from host.simulation.assembly import assembly, contacts, overlap, rotation
from host.simulation.hardware_view import cube
from host.simulation.loads import budget, shoulder_load
from host.simulation.scene import geometry
from host.simulation.target import target_plan

from .checker import CollisionChecker, CollisionError, Conflict, Load, remember
from .paths import circle, move
from .ranking import jumps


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
    center, x, y, angle = circle(a, b, c)
    return center + np.cos(t * angle) * x + np.sin(t * angle) * y


def connect(start, goal, edge, limits, score, tries=240, sampler=None, seed=42):
    """RRT-Connect z dwoma drzewami i skracaniem zaakceptowanych krawędzi."""
    rng = np.random.default_rng(seed)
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


@lru_cache(maxsize=32)
def carried(width, size=BLOCK):
    """Klocek w układzie szczęk. Płaszczyzna chwytu leży 2 mm nad jego dnem."""
    axes = np.array([[0.0, 0, -1], [0, 1, 0], [1, 0, 0]])
    return Load(np.array([2 - size.height_mm / 2, 0, 0]), axes, np.array([size.length_mm, width, size.height_mm]) / 2, True)


def cargo(q, cfg, width):
    parts, tip, _ = assembly(q, cfg)
    return Cargo(carried(width, cfg.block).at(parts, tip))


class Planner:
    def __init__(
        self, cfg, objects=(), margin=5, cancelled=lambda: False, weight=0.5, *, tooling=False, slack=0.0
    ):
        if not 0 <= weight <= 5:
            raise ValueError("Waga poza zakresem")
        if not 0 <= margin <= 100:
            raise ValueError("Margines 0–100 mm")
        self.objects = list(objects)
        self.boxes = [(p, r, h + margin) for p, r, h in (o.box for o in self.objects)]
        self.checker = CollisionChecker(cfg, self.boxes, cancelled=cancelled, tooling=tooling, slack=slack)
        self.hit = None  # para z ostatniej odrzuconej pozycji
        self.conflict = None  # pierwszy konflikt ostatniego odcinka
        self.cfg = cfg
        self.cancelled = cancelled
        self.weight = weight
        self.width = None  # niesiony klocek
        self.placed = None  # klocek opisany przez Load, gdy nie podano szerokości
        self.detour = False
        self.moments = budget(tool=cfg.tool)[1]
        self.free = remember(self.check, 12000)

    @property
    def state(self):
        return self.placed if self.width is None else carried(self.width, self.cfg.block)

    def switch(self, placed=None):
        """Zmiana klocka unieważnia zapamiętane pozycje."""
        if placed is not self.state:
            self.width, self.placed = None, placed
            self.free.cache_clear()

    def load(self, q):
        p = forward_kinematics_from_servos(q, self.cfg.kinematics)
        return abs(
            shoulder_load(
                self.moments, (p.theta1_deg, p.theta1_deg + p.theta2_deg, p.gripper_pitch_deg), self.cfg.springs
            )[1]
        )

    def check(self, q):
        self.hit = self.checker.pose(q, self.state)
        return self.hit is None

    def test(self, q):
        """Pozycja z pamięcią wyników. hit zostaje także dla pozycji sprawdzonej wcześniej."""
        if self.free(tuple(q)):
            return True
        self.hit = self.checker.pose(q, self.state)
        return False

    def edge(self, a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        self.conflict = None
        steps = self.checker.steps(a, b)
        rows = np.linspace(a, b, steps + 1)
        for i, q in enumerate(rows):
            if not self.test(q):
                self.conflict = Conflict(*self.hit, tuple(map(float, q)), i, self.duration(a, b) * i / steps)
                return False
        # Dopiero wolne próbki warto zagęszczać tam, gdzie odstęp jest mały.
        for i, (p, q) in enumerate(zip(rows, rows[1:])):
            if found := self.checker.link(p, q, self.state):
                at, middle, self.hit = found
                when = self.duration(a, b) * (i + at) / steps
                self.conflict = Conflict(*self.hit, tuple(map(float, middle)), i + 1, when)
                return False
        return True

    def fail(self, text, rows):
        """Błąd z przebiegiem do konfliktu. Czas odcinków jak w modelu ruchu."""
        samples = [(list(map(float, rows[0])), 0.0, self.state)]
        clock = 0.0
        for a, b in zip(rows, rows[1:]):
            seconds = self.duration(np.asarray(a), np.asarray(b))
            samples += [
                ((np.asarray(a) + t * np.subtract(b, a)).tolist(), clock + t * seconds, self.state)
                for t in np.linspace(0, 1, max(1, math.ceil(seconds * 25)) + 1)[1:]
            ]
            clock += seconds
        conflict = self.conflict
        if conflict is not None:
            conflict = replace(conflict, index=len(samples), time=clock + (conflict.time or 0.0))
            start, last = np.asarray(rows[-1], float), np.asarray(conflict.q)
            seconds = conflict.time - clock
            for t in np.linspace(0, 1, max(1, math.ceil(seconds * 25)) + 1)[1:]:
                samples.append(((start + t * (last - start)).tolist(), clock + t * seconds, self.state))
            conflict = replace(conflict, index=len(samples) - 1)
            text = f"{text} • {conflict.first} / {conflict.second}"
        return CollisionError(text, conflict, samples, self.objects)

    def cost(self, a, b):
        seconds = self.duration(a, b)
        return seconds * (1 + self.weight * max(self.load(q) for q in (a, (a + b) / 2, b)) / 10)

    def duration(self, a, b):
        ratio = float(np.max(np.abs(np.subtract(a, b)) / self.cfg.firmware.max_speed_deg_s))
        return max(0.10, 1.5 * ratio, math.sqrt(6 * ratio * self.cfg.kinematics.simulation_ramp_s))

    def ends(self, *rows):
        """Odrzuca kolizję w pozycji początkowej albo końcowej."""
        for q in rows:
            if not self.test(q):
                self.conflict = Conflict(*self.hit, tuple(map(float, q)))
                raise self.fail("Kolizja na końcu odcinka", [q])

    def route(self, a, b, seed=42, guided=True):
        """guided: pierwsze dwa punkty nad przeszkodami. Bez nich inne ziarno częściej daje inną trasę."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        limits = np.array(self.cfg.joint_limits, float).T.copy()
        self.ends(a, b)
        if self.edge(a, b):
            return [a, b]
        self.detour = True
        direct = self.conflict

        # Guide the first two extensions above the obstacle set when IK permits.
        guides = []
        top = max((center[2] + half[2] for center, _, half in self.boxes), default=0)
        for endpoint in (a, b) if guided else ():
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

        try:
            result = connect(a, b, self.edge, limits, self.cost, sampler=draw, seed=seed)
        except ValueError as exc:
            self.conflict = direct
            raise self.fail(str(exc), [a]) from exc
        if not all(self.edge(x, y) for x, y in zip(result, result[1:])):
            raise ValueError("Nieprawidłowy objazd")
        return result

    def ik(self, xyz, width=37, roll=90):
        grip = servo(self.cfg, width)
        return np.array(
            target_plan(
                self.cfg, [*self.cfg.rest_angles[:4], float(roll), float(grip)], list(map(float, xyz)), -90
            )[-1][1:]
        )

    def path(self, points, width=37, roll=90):
        rows = [self.ik(p, width, roll) for p in points]
        if found := jumps(rows, self.cfg):
            raise ValueError(str(found[0]))
        return self.follow(rows)

    def follow(self, qs, text="Kolizja trajektorii"):
        for i, (a, b) in enumerate(zip(qs, qs[1:])):
            if not self.edge(a, b):
                raise self.fail(text, qs[: i + 1])
        return qs

    def pick(self, a, b, width=25, roll=90, lift=42):
        require(self.cfg.tool, "klocek")
        a, b = np.array(a, float), np.array(b, float)
        if min(a[2], b[2]) < 2 or not 5 <= lift <= 250:
            raise ValueError("TCP minimum 2 mm nad stołem, podnoszenie 5–250 mm")
        high = max(a[2], b[2]) + lift
        u, v = np.array([*a[:2], high]), np.array([*b[:2], high])
        source, target = (Load.rest(cargo(self.ik(p, width, roll), self.cfg, width).box) for p in (a, b))
        try:
            self.switch(source)
            down = self.path(curve(u, a, count=6), width + 12, roll)
            self.follow([down[-1], self.ik(a, width, roll)], "Kolizja szczęk")
            self.switch(carried(width, self.cfg.block))
            up = self.path(curve(a, u, count=6), width, roll)
            drop = self.path(curve(v, b, count=6), width, roll)
            # Odsunięcie to odwrócone opuszczanie z otwartymi szczękami, przy leżącym klocku.
            self.switch(target)
            retreat = [self.ik(p, width + 12, roll) for p in curve(v, b, count=6)[::-1]]
            self.follow([drop[-1], retreat[0]], "Kolizja szczęk")
            self.follow(retreat, "Kolizja przy odsuwaniu chwytaka")
            self.switch(carried(width, self.cfg.block))
            transfer = self.route(up[-1], drop[0])
            return down + up + transfer[1:-1] + drop + retreat
        finally:
            self.switch()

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
                    valid = not contacts(parts, plate=False)
                    load = self.load(q)
                    for a in np.linspace(*self.cfg.joint_limits[0], 2 * n + 1):
                        turn = rotation(2, a - 90)
                        ok = valid
                        for p, r, h in [*self.boxes, stand.BOX]:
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
    release: float | None = None  # odstęp ramienia od odłożonego klocka przy odsuwaniu
    tool: str = ""  # skrót profilu narzędzia, dla którego powstał plan
    quality: dict | None = None  # dokładność i wykorzystanie limitów trasy wygładzonej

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


def smooth(p, pieces, law="s-curve", corner=0.0, tolerance=0.5, width=37, roll=90):
    """Przejazd po odcinkach i łukach z profilem prędkości, sprawdzony pod kątem kolizji."""
    motion = move(pieces, lambda point: p.ik(point, width, roll), p.cfg, law=law, corner=corner, tolerance=tolerance)
    q, times = motion.q, motion.times
    for i, (a, b) in enumerate(zip(q, q[1:])):
        if not p.edge(a, b):
            share = np.linalg.norm(np.subtract(p.conflict.q, a)) / (np.linalg.norm(b - a) or 1)
            clock = float(times[i] + share * motion.dt)
            passed = [(row.tolist(), float(t), p.state) for row, t in zip(q[: i + 1], times)]
            passed.append((list(p.conflict.q), clock, p.state))
            conflict = replace(p.conflict, index=len(passed) - 1, time=clock)
            text = f"Kolizja trajektorii • {conflict.first} / {conflict.second}"
            raise CollisionError(text, conflict, passed, p.objects)
    nodes = np.unique(np.linspace(0, len(q) - 1, 25).astype(int))
    index = np.searchsorted(nodes, np.arange(len(q)), side="right") - 1
    return Trajectory(
        q[nodes].tolist(),
        [(int(k), row.tolist(), motion.dt if i < len(q) - 1 else 0.0) for i, (k, row) in enumerate(zip(index, q))],
        motion.duration,
        max(p.load(row) for row in q),
        False,
        motion.xyz,
        None,
        None,
        p.cfg.tool.fingerprint,
        motion.summary(),
    )


def schedule(p, rows, width=None, *, stop_at_nodes=False, loads=None):
    """Monotone Hermite spans. Retiming uses derivative bounds of each cubic.

    loads: ładunek (Load albo None) dla każdego odcinka, gdy ruch nie jest zwykłym pick().
    """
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
        elapsed = np.concatenate([[0.0], np.cumsum(times)])
        result = []  # węzeł, kąty, czas od startu
        for i, seconds in enumerate(times):
            # Include every playback point as well as a bound on angular spacing.
            count = max(1, math.ceil(seconds * 30))
            steps = count * math.ceil(p.checker.steps(np.zeros(6), vmax[i]) / count)

            def evaluate(t, i=i):
                return q[i] + t * (left[i] + t * (b[i] + t * a[i]))

            if loads is not None:
                p.switch(loads[i])
            last = None
            for k in range(steps + 1):
                t = k / steps
                row = evaluate(t)
                clock = elapsed[i] + t * seconds
                if not p.test(row):
                    conflict = Conflict(*p.hit, tuple(map(float, row)), len(result), float(clock))
                elif last is not None and (found := p.checker.link(last, row, p.state)):
                    at, middle, pair = found
                    clock -= (1 - at) * seconds / steps
                    conflict = Conflict(*pair, tuple(map(float, middle)), len(result), float(clock))
                else:
                    last = row
                    continue
                passed = [row for row in result if row[2] < clock]
                passed += [
                    (i, evaluate(m / count).tolist(), elapsed[i] + m * seconds / count)
                    for m in range(count)
                    if elapsed[i] + m * seconds / count < clock
                ]
                passed.append((i, list(conflict.q), float(clock)))
                rejected.append((replace(conflict, index=len(passed) - 1), passed))
                return None
            for k in range(count):
                result.append((i, evaluate(k / count).tolist(), float(elapsed[i] + k * seconds / count)))
        result.append((n - 1, q[-1].tolist(), float(elapsed[-1])))
        return result

    rejected = []
    if width is not None:
        # Klocek leży do zamknięcia szczęk i od początku ich otwierania.
        ends = [Load.rest(cargo(q[k], p.cfg, width).box) for k in (7, -8)]
        loads = [ends[0]] * 7 + [carried(width, p.cfg.block)] * (n - 15) + [ends[1]] * 7
    try:
        found = build(True) or build(False)
    finally:
        p.switch()
    if not found:
        conflict, passed = rejected[-1]
        raise CollisionError(
            f"Nie udało się potwierdzić trasy po wygładzeniu • {conflict.first} / {conflict.second}",
            conflict,
            [(row, clock, loads and loads[i]) for i, row, clock in passed],
            p.objects,
        )
    clocks = [clock for _, _, clock in found]
    samples = [
        (i, row, later - clock)
        for (i, row, clock), later in zip(found, [*clocks[1:], clocks[-1]], strict=True)
    ]
    xyz = np.array([geometry(row, p.cfg)[0][-1] for _, row, _ in samples])
    return Trajectory(
        q.tolist(),
        samples,
        sum(t for _, _, t in samples),
        max(p.load(row) for _, row, _ in samples),
        p.detour,
        xyz,
        width,
        None if width is None else p.checker.release([row for i, row, _ in samples if i >= n - 7], ends[1]),
        p.cfg.tool.fingerprint,
    )

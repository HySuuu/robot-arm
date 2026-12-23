"""Wybór rozwiązania IK według odstępu, zapasu kątowego i osobliwości oraz ciągłość trasy. Bez Qt."""

from dataclasses import dataclass
import math

import numpy as np

from host.ik.analysis import (
    WARN_MM,
    Cause,
    Mobility,
    NoSolution,
    Problem,
    closest,
    margins,
    mobility,
    solutions,
)
from host.simulation.scene import geometry

GOOD_MM = 40.0  # większy odstęp nie poprawia już oceny
# Sąsiednie punkty trasy uznajemy za skok, gdy oś obraca się o więcej, a TCP zbacza z odcinka.
JUMP_DEG, JUMP_MM = 25.0, 3.0


@dataclass(frozen=True)
class Weights:
    """Udział składników w koszcie. Każdy składnik ma wartość od 0 do 1."""

    clearance: float = 1.0
    margin: float = 0.5
    mobility: float = 0.5
    travel: float = 0.1

    def __post_init__(self):
        values = self.clearance, self.margin, self.mobility, self.travel
        if not all(math.isfinite(v) and v >= 0 for v in values) or not any(values):
            raise ValueError("Wagi muszą być nieujemne i nie wszystkie równe zeru")


@dataclass(frozen=True)
class Choice:
    q: tuple
    pitch: float
    roll: float
    cost: float
    clearance: float  # mm
    margins: tuple  # zapas osi 1–5 od 0 do 1
    mobility: Mobility

    @property
    def tightest(self):
        """Numer osi z najmniejszym zapasem, od 1."""
        return int(np.argmin(self.margins)) + 1


class Ranking:
    """Ocena rozwiązań dla jednego celu. checker zna przeszkody i aktywne narzędzie."""

    def __init__(self, checker, start, *, grip=90.0, load=None, weights=None):
        self.checker, self.cfg = checker, checker.cfg
        self.start, self.grip, self.load = np.asarray(start, float), float(grip), load
        self.weights = weights or Weights()

    def cost(self, q, clearance, margin, worst):
        w = self.weights
        seconds = np.max(np.abs(np.subtract(q, self.start)) / self.cfg.firmware.max_speed_deg_s)
        return float(
            w.clearance * (1 - min(clearance, GOOD_MM) / GOOD_MM)
            + w.margin * (1 - margin)
            + w.mobility * (1 - min(1.0, worst / (2 * WARN_MM)))
            + w.travel * min(1.0, seconds / 3)
        )

    def rate(self, solution):
        """Choice albo Problem, gdy poza koliduje."""
        q = solution.q
        if pair := self.checker.pose(q, self.load):
            return Problem(Cause.COLLISION, pair=pair)
        gap, _ = self.checker.clearance(q, self.load)
        free, move = margins(q, self.cfg), mobility(q, self.cfg)
        cost = self.cost(q, gap, float(free.min()), move.worst)
        return Choice(q, solution.pitch, solution.roll, cost, gap, tuple(map(float, free)), move)

    def at(self, xyz, pitch, roll):
        """Oceny i przyczyny odrzucenia dla jednej orientacji."""
        found = solutions(xyz, pitch=pitch, roll=roll, cfg=self.cfg, grip=self.grip)
        good = [self.rate(s) for s in found if s.ok]
        if good:
            return [c for c in good if isinstance(c, Choice)], [(p,) for p in good if isinstance(p, Problem)]
        return [], [closest(found).problems]


def spread(center, tolerance, step):
    """Wartości w tolerancji, zawsze ze środkiem i oboma końcami."""
    n = math.ceil(tolerance / step)
    return [center] if n == 0 else [float(center + tolerance * i / n) for i in range(-n, n + 1)]


def rank(ranking, xyz, *, pitch, roll, pitch_tolerance=0.0, roll_tolerance=0.0, step=5.0):
    """Rozwiązania w tolerancji orientacji od najlepszego. Brak rozwiązań zgłasza NoSolution.

    Szczęki są symetryczne, więc sprawdzany jest też obrót osi 5 większy lub mniejszy o 180°.
    """
    if not (0 <= pitch_tolerance <= 90 and 0 <= roll_tolerance <= 90 and step > 0):
        raise ValueError("Tolerancja orientacji 0–90°")
    joint = ranking.cfg.joints[4]
    turns = {
        round(r + flip, 9)
        for r in spread(roll, roll_tolerance, step)
        for flip in (-180, 0, 180)
        if joint.min_deg <= r + flip <= joint.max_deg
    }
    found, rejected = [], []
    for lean in spread(pitch, pitch_tolerance, step):
        for turn in sorted(turns or {roll}, key=lambda t: abs(t - roll)):
            good, bad = ranking.at(xyz, lean, turn)
            found += good
            rejected += bad
    if not found:
        # Kolizja oznacza, że kinematyka się zgadza, więc jest przyczyną najbliższą celu.
        rejected.sort(key=lambda p: (p[0].cause is not Cause.COLLISION, p[0].cause is not Cause.LIMIT, p[0].amount))
        raise NoSolution(rejected[0])
    return sorted(found, key=lambda c: c.cost)


def orient(ranking, xyz, *, pitch, roll, pitch_tolerance=15.0, roll_tolerance=0.0, precision=0.25):
    """Najlepsza orientacja w tolerancji: siatka, a potem zmniejszany krok wokół najlepszego punktu."""
    best = rank(
        ranking, xyz, pitch=pitch, roll=roll, pitch_tolerance=pitch_tolerance, roll_tolerance=roll_tolerance
    )[0]
    # Obrót o 180° opisuje tę samą orientację szczęk, więc tolerancja dotyczy najbliższej z nich.
    center = roll + 180 * round((best.roll - roll) / 180)
    steps = np.array([min(2.5, pitch_tolerance), min(2.5, roll_tolerance)])
    while steps.max() >= precision:
        improved = False
        for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1)):
            if not steps[axis]:
                continue
            lean = best.pitch + (sign * steps[0] if axis == 0 else 0)
            turn = best.roll + (sign * steps[1] if axis == 1 else 0)
            lean = min(pitch + pitch_tolerance, max(pitch - pitch_tolerance, lean))
            turn = min(center + roll_tolerance, max(center - roll_tolerance, turn))
            good, _ = ranking.at(xyz, float(lean), float(turn))
            for item in good:
                if item.cost < best.cost - 1e-9:
                    best, improved = item, True
        if not improved:
            steps = steps / 2
    return best


@dataclass(frozen=True)
class Jump:
    index: int  # odcinek od 1
    axis: int
    degrees: float
    deviation: float  # mm od prostej między punktami

    def __str__(self):
        return (
            f"Skok IK na odcinku {self.index} • oś {self.axis} obraca się o {self.degrees:.0f}°, "
            f"a TCP zbacza o {self.deviation:.0f} mm. Omiń oś podstawy albo zagęść punkty"
        )


def jumps(rows, cfg):
    """Odcinki, na których sąsiednie rozwiązania IK nie są ciągłe."""
    found = []
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        change = np.abs(np.subtract(b, a))[:5]
        if change.max() <= JUMP_DEG:
            continue
        start, middle, end = (
            geometry(list(q), cfg)[0][-1] for q in (a, np.add(a, b) / 2, b)
        )
        off = float(np.linalg.norm(middle - (start + end) / 2))
        if off > JUMP_MM + 0.25 * np.linalg.norm(end - start):
            found.append(Jump(i, int(change.argmax()) + 1, float(change.max()), off))
    return found

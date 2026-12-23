"""Kilka tras z omijaniem przeszkód, ich skracanie, ocena i limit czasu. Bez Qt."""

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import time

import numpy as np

from host.simulation.clearance import Scene
from host.simulation.workbench import Obstacle

from .checker import FAR_MM, CollisionError
from .planner import Planner, Trajectory, schedule

SEED = 42
CUTS = 24  # próby skrótu jednej trasy
CHOICES = {
    "kompromis": "Czas i obciążenie barku",
    "czas": "Najkrótszy czas",
    "moment": "Najmniejszy moment barku",
    "odstęp": "Największy odstęp",
}


def pareto(values):
    """Które wiersze należą do frontu Pareto. Każda kolumna jest minimalizowana."""
    v = np.asarray(values, float)
    return [not any((other <= row).all() and (other < row).any() for other in v) for row in v]


def length(p, rows):
    """Długość trasy w sekundach przy pełnej prędkości najwolniejszej osi odcinka."""
    speed = np.array(p.cfg.firmware.max_speed_deg_s)
    return float(np.max(np.abs(np.diff(np.asarray(rows, float), axis=0)) / speed, axis=1).sum())


def shortcut(p, rows, rng, tries=CUTS):
    """Zastępuje losowe fragmenty odcinkami prostymi w kątach, jeśli są krótsze i wolne od kolizji.

    Odcinki sprawdza planer, więc margines przeszkód obowiązuje także po skróceniu.
    """
    rows = [np.asarray(q, float) for q in rows]
    for _ in range(tries):
        if len(rows) < 3:
            break
        low, high = np.sort(rng.uniform(0, len(rows) - 1, 2))
        i, j = int(low), min(int(high), len(rows) - 2)
        if i == j:
            continue
        a = rows[i] + (low - i) * (rows[i + 1] - rows[i])
        b = rows[j] + (high - j) * (rows[j + 1] - rows[j])
        if length(p, [a, b]) < length(p, [a, *rows[i + 1 : j + 1], b]) - 1e-6 and p.edge(a, b):
            rows = [*rows[: i + 1], a, b, *rows[j + 1 :]]
            rows = [rows[0], *(y for x, y in zip(rows, rows[1:]) if np.abs(y - x).max() > 1e-9)]
    # Zbędne punkty na końcu, bez losowania.
    i = 1
    while i < len(rows) - 1:
        shorter = length(p, [rows[i - 1], rows[i + 1]]) <= length(p, rows[i - 1 : i + 2]) + 1e-9
        if shorter and p.edge(rows[i - 1], rows[i + 1]):
            rows.pop(i)
        else:
            i += 1
    return rows


def clearance(p, trajectory, boxes, every=0.1):
    """Najmniejszy odstęp ramienia od przeszkód bez marginesu [mm], najwyżej FAR_MM."""
    if not boxes:
        return FAR_MM
    found, clock, due = FAR_MM, 0.0, 0.0
    for k, (_, q, dt) in enumerate(trajectory.samples):
        if clock >= due or k == len(trajectory.samples) - 1:
            if p.checker.cancelled():
                raise InterruptedError("Anulowano")
            due = clock + every
            scene = Scene(p.checker.build(tuple(q))[0], boxes)
            pairs = [(n, f"Obiekt {i}") for n in scene.parts for i in range(1, len(boxes) + 1)]
            if gap := scene.nearest(pairs, limit=found):
                found = min(found, gap.mm)
        clock += dt
    return float(found)


@dataclass
class Candidate:
    trajectory: Trajectory
    seed: int
    short: bool  # po skróceniu
    length: float  # s przy pełnej prędkości
    clearance: float  # mm od przeszkód
    front: bool = False

    @property
    def values(self):
        """Czas, moment i ujemny odstęp, każda wartość do minimalizacji."""
        return self.trajectory.duration, self.trajectory.peak, -self.clearance

    def cost(self, weight):
        return self.trajectory.duration * (1 + weight * self.trajectory.peak / 10)


@dataclass
class Found:
    candidates: list
    best: Candidate
    attempts: int
    failures: int
    timeout: bool
    seconds: float
    errors: list = field(default_factory=list)

    @property
    def front(self):
        return [c for c in self.candidates if c.front]


def pick(candidates, choice, weight=0.5):
    if choice not in CHOICES:
        raise ValueError("Nieznany sposób wyboru trasy")
    keys = {
        "kompromis": lambda c: c.cost(weight),
        "czas": lambda c: c.values[0],
        "moment": lambda c: c.values[1],
        "odstęp": lambda c: c.values[2],
    }
    return min(candidates, key=lambda c: (keys[choice](c), c.cost(weight)))


def search(
    cfg,
    start,
    goal,
    objects=(),
    *,
    margin=5,
    weight=0.5,
    seed=SEED,
    attempts=3,
    seconds=60.0,
    choice="kompromis",
    cancelled=lambda: False,
    clock=time.monotonic,
    **options,
):
    """Trasa między punktami TCP. Po limicie czasu zostaje najlepsza z tras sprawdzonych w całości.

    To samo ziarno daje te same trasy, o ile limit czasu nie przerwie obliczeń.
    """
    if not 1 <= attempts <= 50 or not math.isfinite(seconds) or not 0 < seconds <= 600:
        raise ValueError("Próby 1–50, limit czasu do 600 s")
    if choice not in CHOICES:
        raise ValueError("Nieznany sposób wyboru trasy")
    begin = clock()
    p = Planner(
        cfg, objects, margin, lambda: cancelled() or clock() - begin >= seconds, weight, **options
    )
    boxes = [o.box for o in p.objects]
    candidates, errors, tried, timeout = [], [], 0, False

    def keep(rows, number, short):
        trajectory = schedule(p, rows)
        candidates.append(
            Candidate(trajectory, number, short, length(p, rows), clearance(p, trajectory, boxes))
        )

    try:
        a, b = p.ik(start), p.ik(goal)
        p.ends(a, b)
        for i in range(attempts):
            tried += 1
            try:
                rows = p.route(a, b, seed + i, guided=i % 2 == 0)
                keep(rows, seed + i, False)
                if not p.detour:
                    break  # droga wprost jest wolna, inne próby dałyby to samo
                short = shortcut(p, rows, np.random.default_rng(seed + i))
                if length(p, short) < length(p, rows) - 1e-6:
                    keep(short, seed + i, True)
            except InterruptedError:
                raise
            except ValueError as exc:
                errors.append(exc)
    except InterruptedError:
        if cancelled():
            raise
        timeout = True
    if not candidates:
        if timeout:
            raise ValueError(f"Nie znaleziono trasy w {seconds:g} s. Zwiększ limit czasu albo uprość scenę")
        raise next((e for e in errors if isinstance(e, CollisionError)), errors[-1])
    for c, flag in zip(candidates, pareto([c.values for c in candidates])):
        c.front = flag
    failures = sum(1 for i in range(tried - timeout) if not any(c.seed == seed + i for c in candidates))
    return Found(
        candidates, pick(candidates, choice, weight), tried, failures, timeout, clock() - begin, errors
    )


@dataclass(frozen=True)
class Case:
    name: str
    start: tuple
    goal: tuple
    margin: float
    objects: tuple


def read_cases(path):
    """Zestaw scen testowych planera z pliku JSON."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("cases"), list):
        raise ValueError("Wymagany zestaw scen w wersji 1")
    result = []
    for item in data["cases"]:
        try:
            ends = [tuple(map(float, item[key])) for key in ("start", "goal")]
            case = Case(item["name"], *ends, float(item["margin"]), tuple(Obstacle(**o) for o in item["objects"]))
        except (KeyError, TypeError) as exc:
            raise ValueError("Błędne pola sceny") from exc
        if any(len(e) != 3 or not np.isfinite(e).all() for e in ends) or not 0 <= case.margin <= 100:
            raise ValueError(f"Błędne dane sceny {case.name}")
        result.append(case)
    if len({c.name for c in result}) != len(result):
        raise ValueError("Nazwy scen muszą być różne")
    return result

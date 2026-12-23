"""Przeszkody statyczne w mm i programy offline w formacie sekwencji Studio."""

from dataclasses import asdict, dataclass, field
import json

import numpy as np

from host.simulation.assembly import rotation
from host.simulation.hardware_view import cube, cylinder
from host.simulation.show import plan, validate

SHAPES = ("Prostopadłościan", "Walec", "Klocek Jenga")


@dataclass(frozen=True)
class Obstacle:
    kind: str
    x: float
    y: float
    z: float
    length: float
    width: float
    height: float
    yaw: float
    group: int = field(default=0, kw_only=True)  # 0 oznacza obiekt bez grupy

    def __post_init__(self):
        if self.kind not in SHAPES or any(
            type(v) not in (int, float) or not -1000 <= v <= 1000
            for v in (self.x, self.y, self.z, self.length, self.width, self.height, self.yaw)
        ):
            raise ValueError("Sprawdź typ i wartości w zakresie ±1000.")
        if type(self.group) is not int or not 0 <= self.group <= 99:
            raise ValueError("Numer grupy musi być całkowity, od 0 do 99.")
        if self.z < 0 or min(self.length, self.width, self.height) < 1:
            raise ValueError("Dno musi leżeć nad stołem lub na nim. Minimalny wymiar to 1 mm.")
        if self.kind == SHAPES[1] and self.length != self.width:
            raise ValueError("Walec wymaga jednakowej długości i szerokości (średnicy).")
        if self.kind == SHAPES[2] and not self.length > self.width >= self.height:
            raise ValueError("Klocek wieży: długość > szerokość >= wysokość.")

    @property
    def box(self):
        return (
            np.array([self.x, self.y, self.z + self.height / 2]),
            rotation(2, self.yaw),
            np.array([self.length, self.width, self.height]) / 2,
        )

    def mesh(self):
        center, frame, half = self.box
        if self.kind == SHAPES[1]:
            points = (cylinder(24) - [0, 0, 0.5]) * half * [1, 1, 2]
        else:
            points = cube() * half * 2
        return points @ frame.T + center


def record(item):
    """Pola do zapisu. Obiekt bez grupy ma ten sam zapis co w starszych wersjach."""
    fields = asdict(item)
    if not item.group:
        del fields["group"]
    return fields


def scene_json(items):
    return json.dumps({"version": 1, "objects": [record(i) for i in items]}, ensure_ascii=False, indent=2)


def read_scene(path):
    if path.stat().st_size > 64000:
        raise ValueError("Scena przekracza 64 kB.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("objects"), list):
        raise ValueError("Wymagana scena Studio w wersji 1.")
    if len(data["objects"]) > 24:
        raise ValueError("Maksymalnie 24 obiekty.")
    try:
        return [Obstacle(**item) for item in data["objects"]]
    except TypeError as exc:
        raise ValueError("Błędne pola obiektu.") from exc


def instruction(kind, seconds, current, rows, cfg):
    angles = list(rows[-1][1:] if rows else current)
    if kind == "Pozycja":
        angles = list(current)
    elif kind == "HOME":
        angles = list(cfg.rest_angles)
    elif kind in ("Otwórz", "Zamknij"):
        g = cfg.gripper
        gap = g.open_mm if kind == "Otwórz" else g.close_mm
        angles[5] = cfg.joints[5].clamp(90 + (gap - g.w_center) / (g.mm_per_deg * g.direction))
    elif kind != "Czekaj":
        raise ValueError("Nieznana instrukcja.")
    row = [seconds, *angles]
    validate([row, row], cfg)
    return row


def compile_moves(rows, repeats, cfg):
    if type(repeats) is not int or not 1 <= repeats <= 20 or len(rows) * repeats > 200:
        raise ValueError("Dozwolone 1–20 cykli i łącznie do 200 pozycji.")
    validate(rows, cfg)
    return plan(rows * repeats, cfg)


def from_gestures(path, cfg, ik):
    """Próbkuj nagranie co ok. 0,25 s, z zachowaniem obu końców."""
    from host.simulation.playback import sequence

    rows = []
    elapsed = 0.0
    for angles, delay, index, total in sequence(path, cfg, ik):
        if not rows or elapsed >= 0.25 or index == total:
            if len(rows) == 200:
                raise ValueError("Nagranie przekracza 200 pozycji. Wybierz krótsze.")
            rows.append([max(0.1, elapsed) if rows else 1.0, *map(float, angles)])
            elapsed = 0.0
        elapsed += float(delay)
    return validate(rows, cfg)

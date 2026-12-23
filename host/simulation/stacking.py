"""Statyka wieży z prawdziwych klocków: różne masy, środki masy, wysokości i błędy odłożenia.

Klocek leży na belkach niższej warstwy. Gdy mają różne wysokości, opiera się tylko na części z nich.
Każda warstwa musi utrzymać środek masy wszystkiego, co leży wyżej. Sprężystości i drgań model nie liczy.
"""

from dataclasses import dataclass, replace
import math

import cv2
import numpy as np
import yaml

from host.config import BLOCK, BlockConfig
from host.simulation.stability import contact, footprint
from host.simulation.tower import Block, slot

TOUCH = 0.05  # różnica wysokości, przy której sąsiednie klocki nadal podpierają [mm], założenie
EDGE = 1.5  # krawędź obróconego klocka nie jest prostopadła do belki [mm]
FAIL = -math.inf


@dataclass(frozen=True)
class Piece:
    """Jeden zmierzony klocek. com to środek masy względem środka geometrycznego: wzdłuż i w poprzek."""

    size: BlockConfig = BLOCK
    com: tuple = (0.0, 0.0)
    id: int = 0

    @property
    def mass_g(self):
        return self.size.mass_g

    def __post_init__(self):
        dims = (*self.size.size, self.size.mass_g)
        if not all(math.isfinite(v) and v > 0 for v in dims):
            raise ValueError(f"Klocek {self.id}: wymiary i masa muszą być dodatnie.")
        if len(self.com) != 2 or not all(
            abs(c) < side / 2 for c, side in zip(self.com, (self.size.length_mm, self.size.width_mm))
        ):
            raise ValueError(f"Klocek {self.id}: środek masy musi leżeć w klocku.")


FIELDS = {"id", "mass_g", "length_mm", "width_mm", "height_mm", "com_mm"}


def read_set(text, nominal=BLOCK):
    """Komplet z YAML. Brakujące pola klocka mają wartość nominalną."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        raise ValueError("Plik kompletu nie jest poprawnym YAML.") from None
    rows = data.get("blocks") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Komplet wymaga listy blocks.")
    pieces = []
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) - FIELDS:
            raise ValueError(f"Klocek {number}: dozwolone pola to {', '.join(sorted(FIELDS))}.")
        try:
            size = {k: float(v) for k, v in row.items() if k not in ("id", "com_mm")}
            u, v = map(float, row.get("com_mm", (0, 0)))
            key = int(row.get("id", number))
        except (TypeError, ValueError):
            raise ValueError(f"Klocek {number}: podaj liczby, com_mm jako dwie liczby.") from None
        pieces.append(Piece(replace(nominal, **size), (u, v), key))
    if len({p.id for p in pieces}) != len(pieces):
        raise ValueError("Numery klocków w komplecie nie mogą się powtarzać.")
    return pieces


@dataclass
class Support:
    """Podparcie jednej warstwy i środek masy tego, co na niej leży."""

    layer: int
    polygon: np.ndarray | None  # wypukły obrys [mm]
    center: tuple
    mass_g: float
    margin: float

    def report(self):
        return dict(
            layer=self.layer + 1,
            polygon_mm=[] if self.polygon is None else self.polygon.tolist(),
            center_mm=list(self.center),
            mass_g=self.mass_g,
            margin_mm=self.margin if math.isfinite(self.margin) else None,
        )


def hull(points):
    return cv2.convexHull(np.float32(points))[:, 0]


def inside(polygon, point):
    return cv2.pointPolygonTest(polygon.reshape(-1, 1, 2), (float(point[0]), float(point[1])), True)


def resting(spans, c):
    """Podpory belki ze środkiem masy w c. spans: (początek, koniec, wysokość) wzdłuż klocka.

    Zwraca (numery podpór, dwa krańce podparcia) albo None, gdy belka spada z podpór.
    """
    points = sorted((u, h) for a, b, h in spans for u in (a, b))
    if not points[0][0] < c < points[-1][0]:
        return None
    line = None
    for i, (ua, ha) in enumerate(points):
        for ub, hb in points[i + 1 :]:
            if not ua <= c <= ub or ub - ua < 1e-9:
                continue
            at = ha + (hb - ha) * (c - ua) / (ub - ua)
            if line is None or at > line[0] + 1e-9 or (at > line[0] - 1e-9 and ub - ua > line[2] - line[1]):
                line = at, ua, ub, ha, (hb - ha) / (ub - ua)
    _, ua, _, ha, slope = line
    used, ends = [], []
    for i, (a, b, h) in enumerate(spans):
        near = [u for u in (a, b) if ha + slope * (u - ua) - h <= TOUCH]
        if near:
            used.append(i)
            ends += near
    return used, (min(ends), max(ends))


class Tower:
    """Dokłada klocki po kolei i po każdym liczy najmniejszy zapas podparcia."""

    def __init__(self):
        self.layers = []  # na warstwę: (klocki, wysokości góry)
        self.patches = []  # na warstwę: punkty podparcia
        self.masses = []
        self.moments = []
        self.own = math.inf  # najmniejszy zapas pojedynczego klocka
        self.overlap = 0.0  # najgłębsze zajście na sąsiada [mm]

    def copy(self):
        t = Tower()
        t.layers = [list(x) for x in self.layers]
        t.patches = [list(x) for x in self.patches]
        t.masses, t.moments = list(self.masses), list(self.moments)
        t.own, t.overlap = self.own, self.overlap
        return t

    def add(self, layer, block, piece):
        """block: środek i kąt w planie, wymiary bierze z piece."""
        if not 0 <= layer <= len(self.layers):
            raise ValueError("Klocek nie ma na czym leżeć.")
        if layer == len(self.layers):
            self.layers.append([])
            self.patches.append([])
            self.masses.append(0.0)
            self.moments.append(np.zeros(2))
        b = Block(block.x, block.y, block.yaw, block.z, piece.size)
        s, c = math.sin(math.radians(b.yaw)), math.cos(math.radians(b.yaw))
        axis, side = np.array([c, s]), np.array([-s, c])
        origin = np.array([b.x, b.y])
        com = origin + piece.com[0] * axis + piece.com[1] * side
        for other, _ in self.layers[layer]:
            patch = contact(b, other)
            if patch is not None:
                across = (patch.reshape(-1, 2) - origin) @ side
                self.overlap = max(self.overlap, float(np.ptp(across)))
        along = math.inf
        if layer == 0:
            points = footprint(b)
        else:
            spans, found = [], []
            for lower, top in self.layers[layer - 1]:
                patch = contact(b, lower)
                if patch is not None:
                    patch = patch.reshape(-1, 2)
                    u = (patch - origin) @ axis
                    spans.append((float(u.min()), float(u.max()), top))
                    found.append(patch)
            rest = resting(spans, float((com - origin) @ axis)) if spans else None
            if rest is None:
                self.own = FAIL
                return self
            used, (low, high) = rest
            along = min(float((com - origin) @ axis) - low, high - float((com - origin) @ axis))
            points = np.vstack([found[i] for i in used])
            u = (points - origin) @ axis
            points = points[(u >= low - EDGE) & (u <= high + EDGE)]
        if len(points) < 3:
            self.own = FAIL
            return self
        self.own = min(self.own, inside(hull(points), com), along)
        self.layers[layer].append((b, piece.size.height_mm))
        self.patches[layer].extend(points)
        self.masses[layer] += piece.mass_g
        self.moments[layer] = self.moments[layer] + piece.mass_g * com
        return self

    def supports(self):
        rows = []
        mass, moment = 0.0, np.zeros(2)
        for layer in reversed(range(len(self.layers))):
            mass += self.masses[layer]
            moment = moment + self.moments[layer]
            if not mass or len(self.patches[layer]) < 3:
                rows.append(Support(layer, None, (math.nan, math.nan), mass, FAIL))
                continue
            center = moment / mass
            polygon = hull(self.patches[layer])
            rows.append(Support(layer, polygon, tuple(center.tolist()), mass, inside(polygon, center)))
        return rows[::-1]

    @property
    def margin(self):
        if self.own == FAIL:
            return FAIL
        return min(self.own, *(s.margin for s in self.supports()))


def nominal(count, size=BLOCK):
    return [Piece(size, id=i + 1) for i in range(count)]


def stack(order, pieces, size=BLOCK, moved=None):
    """Zapas po każdym klocku i gotowa wieża. order: numery pól od 0, moved: (dx, dy, kąt) każdego klocka."""
    t = Tower()
    history = []
    for i, (index, piece) in enumerate(zip(order, pieces, strict=True)):
        b = slot(index, size)
        if moved is not None:
            dx, dy, turn = map(float, moved[i])
            b = replace(b, x=b.x + dx, y=b.y + dy, yaw=b.yaw + turn)
        t.add(index // 3, b, piece)
        history.append(t.margin)
        if history[-1] == FAIL:
            history += [FAIL] * (len(order) - len(history))
            break
    return history, t


@dataclass(frozen=True)
class Spread:
    """Odchylenia standardowe. Wartości domyślne to założenia do czasu pomiarów."""

    xy_mm: float = 1.0  # odłożenie, każda oś
    turn_deg: float = 0.7
    mass_g: float = 1.5
    com_mm: float = 1.0
    height_mm: float = 0.1
    width_mm: float = 0.1
    length_mm: float = 0.1

    def __post_init__(self):
        if not all(math.isfinite(v) and v >= 0 for v in vars(self).values()):
            raise ValueError("Rozrzuty muszą być skończone i nieujemne.")


def draw(count, size, spread, rng, pieces=None):
    """Losowy komplet i błędy odłożenia. Podany komplet zostaje, losuje się tylko odłożenie."""
    moved = np.column_stack([rng.normal(0, spread.xy_mm, (count, 2)), rng.normal(0, spread.turn_deg, count)])
    if pieces is not None:
        return list(pieces[:count]), moved

    def sample(mean, sigma):
        # Fizyczny klocek nie ma ujemnej masy ani zerowej wysokości.
        return np.clip(rng.normal(mean, sigma, count), 0.5 * mean, 1.5 * mean)

    rows = zip(
        sample(size.length_mm, spread.length_mm),
        sample(size.width_mm, spread.width_mm),
        sample(size.height_mm, spread.height_mm),
        sample(size.mass_g, spread.mass_g),
        np.clip(rng.normal(0, spread.com_mm, (count, 2)), -0.4 * size.width_mm, 0.4 * size.width_mm),
    )
    found = [
        Piece(replace(size, length_mm=float(a), width_mm=float(b), height_mm=float(h), mass_g=float(m)), tuple(c.tolist()), i + 1)
        for i, (a, b, h, m, c) in enumerate(rows)
    ]
    return found, moved


def simulate(order, size=BLOCK, spread=Spread(), samples=500, seed=0, pieces=None, cancel=lambda: False):
    """Tablica samples × klocki z najmniejszym zapasem do tego klocka włącznie oraz zajścia na sąsiada."""
    rng = np.random.default_rng(seed)
    margins, overlaps = np.empty((samples, len(order))), np.empty(samples)
    for k in range(samples):
        if cancel():
            raise InterruptedError("Anulowano")
        found, moved = draw(len(order), size, spread, rng, pieces)
        history, tower = stack(order, found, size, moved)
        margins[k] = np.minimum.accumulate(history)
        overlaps[k] = tower.overlap
    return margins, overlaps


def robust_order(count, size=BLOCK, spread=Spread(), pieces=None, *, width=4, samples=60, seed=0, cancel=lambda: False):
    """Kolejność pól z beam search. Ocena: 5. percentyl najmniejszego zapasu na tych samych losowaniach.

    Klocki przychodzą w kolejności z podajnika, więc kolejność pól decyduje też o tym, gdzie trafi który klocek.
    """
    if pieces is not None and len(pieces) < count:
        raise ValueError(f"Komplet ma {len(pieces)} klocków, potrzeba {count}.")
    rng = np.random.default_rng(seed)
    cases = [draw(count, size, spread, rng, pieces) for _ in range(samples)]
    beam = [((), [Tower() for _ in cases], np.full(samples, math.inf))]
    for step in range(count):
        layer = step // 3
        found = []
        for order, towers, lowest in beam:
            for index in range(3 * layer, 3 * layer + 3):
                if index in order:
                    continue
                if cancel():
                    raise InterruptedError("Anulowano")
                b = slot(index, size)
                new, low = [], lowest.copy()
                for k, (tower, (drawn, moved)) in enumerate(zip(towers, cases)):
                    if low[k] == FAIL:
                        new.append(tower)
                        continue
                    dx, dy, turn = moved[step]
                    placed = replace(b, x=b.x + dx, y=b.y + dy, yaw=b.yaw + turn)
                    t = tower.copy().add(layer, placed, drawn[step])
                    low[k] = min(low[k], t.margin)
                    new.append(t)
                score = float(np.percentile(np.maximum(low, -1e3), 5)), float(np.maximum(low, -1e3).mean())
                found.append((score, (*order, index), new, low))
        # Przy równym wyniku zostaje ta sama kolejność na każdym komputerze.
        found.sort(key=lambda f: (-round(f[0][0], 6), -round(f[0][1], 6), f[1]))
        beam = [(order, towers, low) for _, order, towers, low in found[:width]]
    order, _, low = beam[0]
    return list(order), float(np.percentile(np.maximum(low, -1e3), 5))

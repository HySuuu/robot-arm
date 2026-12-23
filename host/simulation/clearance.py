"""Odstępy i kontakty rzeczywistych siatek STL. Wymaga python-fcl, wymiary w mm."""

from dataclasses import dataclass
from functools import lru_cache

import fcl
import numpy as np

from host.simulation.assembly import mesh
from host.simulation.pairs import checked, group


@dataclass(frozen=True)
class Gap:
    first: str
    second: str
    mm: float  # 0 oznacza przecięcie powierzchni lub część wewnątrz drugiej
    points: tuple | None = None

    @property
    def pair(self):
        return self.first, self.second


@lru_cache(maxsize=64)
def model(name):
    points, faces = np.unique(mesh(name).reshape(-1, 3), axis=0, return_inverse=True)
    bvh = fcl.BVHModel()
    bvh.beginModel(len(points), len(faces) // 3)
    bvh.addSubModel(points.astype(float), faces.reshape(-1, 3))
    bvh.endModel()
    return bvh


def inside(point, triangles):
    """Parzystość przecięć półprostej z zamkniętą siatką."""
    ray = np.array([0.5377, 0.2919, 0.7910])
    a = triangles[:, 0]
    u, v = triangles[:, 1] - a, triangles[:, 2] - a
    p = np.cross(ray, v)
    det = np.einsum("ij,ij->i", u, p)
    safe = np.where(np.abs(det) < 1e-12, np.inf, det)
    s = point - a
    x = np.einsum("ij,ij->i", s, p) / safe
    q = np.cross(s, u)
    y = q @ ray / safe
    t = np.einsum("ij,ij->i", v, q) / safe
    return bool(np.count_nonzero((x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0) & np.isfinite(safe)) % 2)


class Scene:
    """Części w położeniu z assembly() oraz opcjonalne prostopadłościany przeszkód."""

    def __init__(self, parts, boxes=()):
        self.solids = {}
        self.surface = {}
        self.low, self.high = {}, {}
        for tag, (name, axes, origin) in parts.poses.items():
            solid = fcl.CollisionObject(model(name), fcl.Transform(axes, origin))
            self.add(tag, solid, parts[tag], *parts.span(tag))
        self.parts = list(self.solids)
        for i, box in enumerate(boxes, 1):
            self.box(f"Obiekt {i}", box)

    def box(self, tag, box):
        center, axes, half = box
        solid = fcl.CollisionObject(fcl.Box(*(2 * np.asarray(half, float))), fcl.Transform(axes, center))
        span = np.abs(axes) @ half
        self.add(tag, solid, None, center - span, center + span)

    def add(self, tag, solid, triangles, low, high):
        self.solids[tag] = solid
        self.surface[tag] = triangles
        self.low[tag], self.high[tag] = low, high

    def pairs(self):
        extra = [name for name in self.solids if name not in self.parts]
        return checked(self.parts) + [(part, box) for box in extra for part in self.parts]

    def bound(self, a, b):
        """Dolne ograniczenie odstępu z prostopadłościanów osiowych."""
        return float(
            np.linalg.norm(np.maximum(0, np.maximum(self.low[a] - self.high[b], self.low[b] - self.high[a])))
        )

    def touching(self, a, b):
        if self.bound(a, b) > 0:
            return False
        request, result = fcl.CollisionRequest(), fcl.CollisionResult()
        if fcl.collide(self.solids[a], self.solids[b], request, result):
            return True
        # Siatki to powierzchnie, więc część zamkniętą w drugiej trzeba wykryć osobno.
        return any(
            self.surface[x] is not None
            and self.surface[y] is not None
            and np.all(self.low[y] >= self.low[x])
            and np.all(self.high[y] <= self.high[x])
            and inside(self.surface[y][0, 0].astype(float), self.surface[x].astype(float))
            for x, y in ((a, b), (b, a))
        )

    def gap(self, a, b):
        if self.touching(a, b):
            return Gap(a, b, 0.0)
        result = fcl.DistanceResult()
        mm = fcl.distance(
            self.solids[a], self.solids[b], fcl.DistanceRequest(enable_nearest_points=True), result
        )
        return Gap(a, b, max(0.0, float(mm)), tuple(np.array(p) for p in result.nearest_points))

    def contacts(self, pairs=None):
        return [pair for pair in (self.pairs() if pairs is None else pairs) if self.touching(*pair)]

    def table(self, names=None):
        """Najniższy punkt ruchomej części nad płaszczyzną Z = 0."""
        moving = [n for n in self.parts if group(n) > 0 and (names is None or n in names)]
        if not moving:
            return None
        name = min(moving, key=lambda n: self.low[n][2])
        points = self.surface[name].reshape(-1, 3)
        point = points[points[:, 2].argmin()].astype(float)
        if point[2] <= 0:
            return Gap(name, "stół", 0.0)
        return Gap(name, "stół", float(point[2]), (point, point * [1, 1, 0]))

    def nearest(self, pairs=None, limit=float("inf")):
        """Najmniejszy odstęp. Pary dalsze niż bieżące minimum lub limit odpadają po ograniczeniu."""
        best = None
        for bound, a, b in sorted((self.bound(*p), *p) for p in (self.pairs() if pairs is None else pairs)):
            if bound >= (limit if best is None else min(limit, best.mm)):
                break
            found = self.gap(a, b)
            if best is None or found.mm < best.mm:
                best = found
        return best

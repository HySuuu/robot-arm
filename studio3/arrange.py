"""Układanie obiektów sceny: wskazanie promieniem, oparcie na stole lub innym obiekcie i grupy. Bez Qt."""

from dataclasses import replace
from typing import NamedTuple

import cv2
import numpy as np

from host import stand
from host.simulation.workbench import SHAPES

EPS = 1e-9
# Nazwy z kontroli kolizji i ich odpowiedniki na scenie.
ALIAS = {"klocek": "Klocek", stand.NAME: "platforma"}


def shown(name):
    return f"Obiekt {name[2:]}" if name.startswith("SC") and name[2:].isdigit() else ALIAS.get(name, name)


def local_frame(name, parts, objects):
    """Środek i osie własne części albo obiektu. Osprzęt nie ma zapisanego układu."""
    if name in parts:
        return parts.bounds[name][0], parts.poses[name][1]
    if name and name.startswith("Obiekt "):
        center, axes, _ = objects[int(name.split()[1]) - 1].box
        return center, axes
    return None


# Promień


def ray(matrix, x, y, w, h):
    """Promień przez piksel obrazu w × h. matrix to macierz widoku i rzutu OpenGL."""
    u, v = 2 * x / w - 1, 1 - 2 * y / h
    near, far = np.linalg.solve(matrix, np.array([[u, v, -1, 1], [u, v, 1, 1]], float).T).T
    near, far = near[:3] / near[3], far[:3] / far[3]
    return near, (far - near) / np.linalg.norm(far - near)


def flat_ray(transform, x, y):
    """Promień rzutu równoległego z placement(). Biegnie w głąb ekranu."""
    m = np.asarray(transform, float)
    back = m[2, :3] / np.linalg.norm(m[2, :3])
    return np.linalg.solve(m[:, :3], np.array([x, y, 0]) - m[:, 3]) + back * 5000, -back


class Hit(NamedTuple):
    name: str
    point: np.ndarray
    inside: bool  # promień wychodzi z bryły, więc początek jest w materiale


def cast(meshes, origin, way, cut=None):
    """Pierwsza siatka na promieniu: Hit albo None. cut odrzuca punkty za płaszczyzną przekroju."""
    names = [n for n, tri in meshes.items() if len(tri)]
    if not names:
        return None
    tri = np.concatenate([np.asarray(meshes[n], float) for n in names])
    starts = np.cumsum([len(meshes[n]) for n in names])
    a, ab, ac = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    p = np.cross(way, ac)
    det = np.einsum("ij,ij->i", ab, p)
    usable = np.abs(det) > EPS
    a, ab, ac, p, det = a[usable], ab[usable], ac[usable], p[usable], det[usable]
    s = origin - a
    u = np.einsum("ij,ij->i", s, p) / det
    q = np.cross(s, ab)
    v = q @ way / det
    t = np.einsum("ij,ij->i", ac, q) / det
    hit = (u >= -EPS) & (v >= -EPS) & (u + v <= 1 + EPS) & (t > EPS)
    if cut is not None:
        points = origin + np.where(hit, t, 0)[:, None] * way
        hit &= points @ np.asarray(cut[:3]) + cut[3] <= 0
    if not hit.any():
        return None
    i = int(np.argmin(np.where(hit, t, np.inf)))
    index = np.flatnonzero(usable)[i]
    return Hit(names[int(np.searchsorted(starts, index, side="right"))], origin + t[i] * way, bool(det[i] < 0))


def on_level(origin, way, z):
    """Przecięcie promienia z poziomem z albo None, gdy promień tam nie dociera."""
    if abs(way[2]) < 1e-6:
        return None
    t = (z - origin[2]) / way[2]
    return origin + t * way if t > 0 else None


# Oparcie


def footprint(item):
    """Wypukły obrys obiektu z góry."""
    x, y = item.box[0][:2]
    if item.kind == SHAPES[1]:
        a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        points = np.column_stack((np.cos(a), np.sin(a))) * item.length / 2
    else:
        points = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * [item.length / 2, item.width / 2]
        points = points @ item.box[1][:2, :2].T
    return (points + [x, y]).astype(np.float32)


PLATE = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], np.float32) * stand.HALF


def support(item, others):
    """Najwyższa powierzchnia pod obrysem: blat, płyta podstawy albo wierzch innego obiektu."""
    outline = footprint(item)
    area = cv2.contourArea(outline)
    level = 0.0
    for shape, top in [(PLATE, stand.THICK), *((footprint(o), o.z + o.height) for o in others)]:
        shared = cv2.intersectConvexConvex(outline, shape)[0]
        # Samo zetknięcie boków nie jest oparciem.
        if shared > 0.001 * area and top > level:
            level = float(top)
    return level


def members(objects, index):
    """Numery obiektów poruszających się razem z obiektem index."""
    group = objects[index].group
    return [i for i, o in enumerate(objects) if i == index or group and o.group == group]


def settle(objects, moved):
    """Stawia przeniesione obiekty na tym, co mają pod sobą. Układ wewnątrz grupy się nie zmienia."""
    moved = set(moved)
    if not moved:
        return list(objects)
    rest = [o for i, o in enumerate(objects) if i not in moved]
    lift = max(support(objects[i], rest) - objects[i].z for i in moved)
    return [replace(o, z=round(o.z + lift, 6)) if i in moved else o for i, o in enumerate(objects)]


def move(objects, moved, dx=0.0, dy=0.0, turn=0.0, pivot=None):
    """Przesuwa i obraca obiekty jak jedną bryłę wokół pivot, domyślnie wokół środka grupy."""
    moved = list(moved)
    if not moved:
        return list(objects)
    result = list(objects)
    centers = np.array([[objects[i].x, objects[i].y] for i in moved], float)
    pivot = centers.mean(0) if pivot is None else np.asarray(pivot, float)
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    places = (centers - pivot) @ np.array([[c, s], [-s, c]]) + pivot + [dx, dy]
    for i, (x, y) in zip(moved, places):
        yaw = (objects[i].yaw + turn + 180) % 360 - 180 if turn else objects[i].yaw
        result[i] = replace(objects[i], x=round(float(x), 6), y=round(float(y), 6), yaw=yaw)
    return result


def snap(value, step):
    return round(value / step) * step if step else value


def regroup(objects, chosen):
    """Łączy zaznaczone obiekty, razem z ich dotychczasowymi grupami, w jedną."""
    chosen = {j for i in chosen for j in members(objects, i)}
    if len(chosen) < 2:
        raise ValueError("Zaznacz co najmniej dwa obiekty.")
    used = {o.group for i, o in enumerate(objects) if i not in chosen}
    number = next(n for n in range(1, 100) if n not in used)
    return [replace(o, group=number) if i in chosen else o for i, o in enumerate(objects)]


def ungroup(objects, chosen):
    chosen = {j for i in chosen for j in members(objects, i)}
    return [replace(o, group=0) if i in chosen else o for i, o in enumerate(objects)]

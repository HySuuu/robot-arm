"""Punkty z głębi w układzie robota: filtr, płaszczyzna blatu i przeszkody dla planera."""

from dataclasses import dataclass
import math

import cv2
import numpy as np

from host import stand
from host.simulation.workbench import SHAPES, Obstacle

from .depth import rigid
from .lens import Plane
from .watch import FIELD, locate

# Założenia do sprawdzenia na prawdziwej kamerze.
RANGE_MM = 150.0, 2000.0
STEP_MM = 10.0  # skok głębi między sąsiadami, przy którym piksel leży na krawędzi
SPECKLE_PX = 40
TABLE_MM = 4.0  # odległość punktu od dopasowanej płaszczyzny
TILT_DEG = 10.0
LOW_MM = 8.0  # od tej wysokości nad blatem lub płytą punkt należy do przeszkody
CELL_MM = 4.0
AREA_MM2 = 120.0
REACH_MM = 450.0  # dalsze przedmioty nie sięgają ramienia
BODY_MM = 105.0  # obudowa i obrotnica wokół osi, zna je planer


def camera_pose(frame):
    """Macierz 4 × 4 z układu koloru do robota, wyznaczona z czterech znaczników na blacie."""
    sensor = frame.rig.color
    flat = cv2.undistort(frame.color, sensor.matrix, sensor.distortion)
    plane = Plane.fit(FIELD, locate(flat), sensor.matrix, np.zeros(5))
    turn = cv2.Rodrigues(plane.rotation)[0]
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = turn.T, -turn.T @ plane.shift.ravel()
    return pose


def reliable(depth, limits=RANGE_MM):
    """Maska pewnych pikseli i liczba odrzuconych według przyczyny."""
    seen = depth > 0
    inside = seen & (depth >= limits[0]) & (depth <= limits[1])
    # Brakujący sąsiad nie jest krawędzią, więc nie bierze udziału w porównaniu.
    window = np.ones((3, 3), np.uint8)
    high = cv2.dilate(np.where(inside, depth, -np.inf).astype(np.float32), window)
    low = cv2.erode(np.where(inside, depth, np.inf).astype(np.float32), window)
    with np.errstate(invalid="ignore"):
        smooth = inside & (high - low <= STEP_MM)
    small = np.where(smooth, np.minimum(depth, 32000), 0).astype(np.int16)
    cv2.filterSpeckles(small, 0, SPECKLE_PX, STEP_MM)
    good = smooth & (small > 0)
    reasons = {
        "brak pomiaru": ~seen,
        "poza zakresem": seen & ~inside,
        "krawędź": inside & ~smooth,
        "drobna plama": smooth & ~good,
    }
    return good, {k: int(v.sum()) for k, v in reasons.items()}


def rays(sensor, pixels):
    """Kierunki (x, y, 1) w układzie kamery."""
    xy = cv2.undistortPoints(np.asarray(pixels, float).reshape(-1, 1, 2), sensor.matrix, sensor.distortion)
    return np.column_stack([xy.reshape(-1, 2), np.ones(len(xy))])


def robot_points(frame, pose, mask=None):
    """Punkty z głębi w układzie robota [mm]. pose przenosi układ koloru do robota."""
    mask = frame.depth > 0 if mask is None else mask
    v, u = np.nonzero(mask)
    if not len(u):
        return np.zeros((0, 3))
    points = rays(frame.rig.depth, np.column_stack([u, v])) * frame.depth[v, u, None]
    matrix = rigid(pose, "Położenie kamery") @ frame.rig.depth_to_color
    return points @ matrix[:3, :3].T + matrix[:3, 3]


@dataclass(frozen=True)
class Table:
    """Blat znaleziony w głębi: normal · p + offset to wysokość punktu nad blatem [mm]."""

    normal: np.ndarray
    offset: float
    rms_mm: float
    share: float  # część punktów leżąca na blacie

    def height(self, points):
        return points @ self.normal + self.offset

    @property
    def tilt_deg(self):
        return math.degrees(math.acos(min(1.0, self.normal[2])))

    def level(self, points):
        """Punkty po usunięciu przechyłu i różnicy wysokości względem Z = 0 robota."""
        axis = np.cross(self.normal, [0, 0, 1])
        turn = cv2.Rodrigues(axis / max(np.linalg.norm(axis), 1e-12) * math.radians(self.tilt_deg))[0]
        return points @ turn.T + [0, 0, self.offset]


def find_table(points, *, seed=0, tries=200):
    """Największa prawie pozioma płaszczyzna: RANSAC i dopasowanie do wszystkich zgodnych punktów."""
    points = np.asarray(points, float)
    if len(points) < 500:
        raise ValueError("Za mało pewnych punktów, żeby znaleźć blat.")
    rng = np.random.default_rng(seed)
    sample = points[rng.choice(len(points), min(len(points), 8000), replace=False)]
    best, count = None, 0
    for _ in range(tries):
        a, b, c = sample[rng.choice(len(sample), 3, replace=False)]
        normal = np.cross(b - a, c - a)
        size = np.linalg.norm(normal)
        if size < 1000:  # punkty prawie na jednej prostej
            continue
        normal = normal / size * (1 if normal[2] >= 0 else -1)
        if normal[2] < math.cos(math.radians(TILT_DEG)):
            continue
        near = int((np.abs((sample - a) @ normal) < TABLE_MM).sum())
        if near > count:
            best, count = (normal, -float(a @ normal)), near
    if best is None or count < 0.25 * len(sample):
        raise ValueError("Nie znaleziono blatu. Odsłoń stół i sprawdź położenie kamery.")
    normal, offset = best
    for _ in range(3):
        near = points[np.abs(points @ normal + offset) < TABLE_MM]
        middle = near.mean(axis=0)
        normal = np.linalg.eigh(np.cov((near - middle).T))[1][:, 0]
        normal = normal * (1 if normal[2] >= 0 else -1)
        offset = -float(middle @ normal)
    gap = points @ normal + offset
    near = np.abs(gap) < TABLE_MM
    return Table(normal, offset, float(np.sqrt(np.mean(gap[near] ** 2))), float(near.mean()))


@dataclass(frozen=True)
class Scene:
    table: Table
    obstacles: list
    raw: list  # te same przeszkody bez zapasu
    unseen_cm2: float  # blat w zasięgu, którego kamera nie zmierzyła
    rejected: dict

    def warnings(self):
        found = []
        if self.table.tilt_deg > 1 or abs(self.table.offset) > 5:
            found.append(
                f"Blat odbiega od układu robota o {self.table.tilt_deg:.1f}° i {abs(self.table.offset):.1f} mm. "
                "Sprawdź znaczniki i kalibrację."
            )
        if self.unseen_cm2 > 20:
            found.append(
                f"Kamera nie widzi {self.unseen_cm2:.0f} cm² blatu w zasięgu. Tam może stać przeszkoda."
            )
        return found


def known(points):
    """Punkty należące do płyty podstawy albo obudowy ramienia, które planer już zna."""
    x, y, z = points.T
    side = np.maximum(np.abs(x), np.abs(y))
    # Zapas 5 mm obejmuje niedokładność położenia kamery.
    return (side < stand.HALF + 5) & (z < stand.THICK + LOW_MM) | (np.hypot(x, y) < BODY_MM)


def grid(points):
    """Numery komórek (wiersz, kolumna) kwadratu ±REACH_MM."""
    return np.floor((points[:, 1::-1] + REACH_MM) / CELL_MM).astype(int)


def boxes(points, *, margin=8.0, oriented=True):
    """Obwiednie grup punktów wypoziomowanych: OBB albo AABB. Dół sięga blatu, bo kamera go nie widzi."""
    x, y, z = points.T
    keep = (z > LOW_MM) & (np.maximum(np.abs(x), np.abs(y)) < REACH_MM) & ~known(points)
    points = points[keep]
    size = math.ceil(2 * REACH_MM / CELL_MM)
    cells = np.zeros((size, size), np.uint8)
    index = grid(points)
    cells[index[:, 0], index[:, 1]] = 1
    # Odrzucone krawędzie dzielą przedmiot na części, dlatego łączone są też sąsiednie grupy.
    _, labels = cv2.connectedComponents(cv2.morphologyEx(cells, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)))
    owner = labels[index[:, 0], index[:, 1]]
    result = []
    for label in range(1, labels.max() + 1):
        part = points[owner == label]
        if len(part) < 5 or (cells[labels == label].sum()) * CELL_MM**2 < AREA_MM2:
            continue
        flat = part[:, :2].astype(np.float32)
        if oriented:
            (cx, cy), (w, h), yaw = cv2.minAreaRect(flat)
        else:
            low, high = flat.min(axis=0), flat.max(axis=0)
            (cx, cy), (w, h), yaw = (low + high) / 2, high - low, 0.0
        if w < h and oriented:
            w, h, yaw = h, w, yaw + 90
        top = float(np.percentile(part[:, 2], 99))
        result.append(
            Obstacle(
                SHAPES[0],
                float(cx),
                float(cy),
                0.0,
                float(w + 2 * margin),
                float(h + 2 * margin),
                top + margin,
                float((yaw + 90) % 180 - 90),
            )
        )
    return sorted(result, key=lambda o: (o.y, o.x))


def unseen(points):
    """Powierzchnia blatu w zasięgu ramienia, na którą nie przypada żaden punkt [cm²]."""
    from host.vision.platform import RADIUS

    size = math.ceil(2 * REACH_MM / CELL_MM)
    cells = np.zeros((size, size), np.uint8)
    inside = points[np.abs(points[:, :2]).max(axis=1) < REACH_MM]
    index = grid(inside)
    cells[index[:, 0], index[:, 1]] = 1
    # Pojedyncze puste komórki to rzadkie próbkowanie, a nie zasłonięte miejsce.
    cells = cv2.morphologyEx(cells, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    middle = (np.arange(size) + 0.5) * CELL_MM - REACH_MM
    x, y = np.meshgrid(middle, middle)
    area = (np.hypot(x, y) < RADIUS) & (x > 0) & (np.maximum(np.abs(x), np.abs(y)) > stand.HALF + 5)
    return float((area & (cells == 0)).sum() * CELL_MM**2 / 100)


def read(frame, pose=None, *, margin=8.0, oriented=True):
    """Przeszkody z jednej klatki RGB-D. Bez pose położenie kamery wyznaczają znaczniki."""
    pose = camera_pose(frame) if pose is None else pose
    mask, rejected = reliable(frame.depth)
    points = robot_points(frame, pose, mask)
    table = find_table(points)
    points = table.level(points)
    raw = boxes(points, margin=0.0, oriented=oriented)
    obstacles = boxes(points, margin=margin, oriented=oriented)
    if len(obstacles) > 24:
        raise ValueError("Ponad 24 przeszkody. Uprzątnij blat albo sprawdź jakość głębi.")
    return Scene(table, obstacles, raw, unseen(points), rejected)

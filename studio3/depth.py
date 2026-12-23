"""Zapis RGB-D: format klatki, odczyt z dysku i łączenie obrazów według czasu. Nie wymaga kamery."""

from collections import deque
from dataclasses import dataclass, field
import json
import math
from pathlib import Path, PurePosixPath

import cv2
import numpy as np

INFO = "kamera.json"
LISTS = {"color": "rgb.txt", "depth": "depth.txt"}
LIMIT_MS = 20.0  # największa różnica czasu obrazu i głębi


@dataclass(frozen=True)
class Sensor:
    """Kalibracja jednego obrazu: rozmiar (szerokość, wysokość), macierz i dystorsja."""

    size: tuple
    matrix: np.ndarray
    distortion: np.ndarray

    def __post_init__(self):
        size = tuple(int(v) for v in self.size)
        matrix = np.asarray(self.matrix, float)
        lens = np.asarray(self.distortion, float).ravel()
        if (
            len(size) != 2
            or min(size) < 1
            or matrix.shape != (3, 3)
            or lens.size not in (4, 5, 8, 12, 14)
            or not (np.isfinite(matrix).all() and np.isfinite(lens).all())
            or min(matrix[0, 0], matrix[1, 1]) <= 0
            or not np.allclose(matrix[2], [0, 0, 1])
        ):
            raise ValueError("Niepoprawna kalibracja obrazu RGB-D.")
        for name, value in dict(size=size, matrix=matrix, distortion=lens).items():
            object.__setattr__(self, name, value)


def rigid(matrix, name):
    """Macierz 4 × 4 obrotu i przesunięcia [mm]."""
    m = np.asarray(matrix, float)
    if (
        m.shape != (4, 4)
        or not np.isfinite(m).all()
        or not np.allclose(m[3], [0, 0, 0, 1])
        or not np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3), atol=1e-3)
        or np.linalg.det(m[:3, :3]) < 0
    ):
        raise ValueError(f"{name}: wymagana macierz 4 × 4 obrotu i przesunięcia w mm.")
    return m


@dataclass(frozen=True)
class Rig:
    """Oba obrazy kamery i przejście z układu głębi do układu koloru."""

    color: Sensor
    depth: Sensor
    depth_to_color: np.ndarray = field(default_factory=lambda: np.eye(4))

    def __post_init__(self):
        object.__setattr__(self, "depth_to_color", rigid(self.depth_to_color, "Głębia do koloru"))


@dataclass(frozen=True)
class Frame:
    """Obraz BGR i głębia wzdłuż osi kamery [mm]. Zero oznacza brak pomiaru. Czas w sekundach."""

    color: np.ndarray
    depth: np.ndarray
    rig: Rig
    color_time: float = 0.0
    depth_time: float = 0.0

    def __post_init__(self):
        depth = np.asarray(self.depth, np.float32)
        if self.color.dtype != np.uint8 or self.color.shape != (*self.rig.color.size[::-1], 3):
            raise ValueError("Obraz nie pasuje do kalibracji koloru.")
        if depth.shape != self.rig.depth.size[::-1]:
            raise ValueError("Głębia nie pasuje do kalibracji.")
        if not np.isfinite(depth).all() or depth.min() < 0:
            raise ValueError("Głębia musi być liczbą od zera w górę.")
        if not (math.isfinite(self.color_time) and math.isfinite(self.depth_time)):
            raise ValueError("Niepoprawny czas klatki.")
        object.__setattr__(self, "depth", depth)

    @property
    def gap_ms(self):
        return 1000 * abs(self.color_time - self.depth_time)


class Sync:
    """Łączy obraz z najbliższą w czasie głębią, każdą klatkę najwyżej raz."""

    def __init__(self, limit_ms=LIMIT_MS, size=30):
        if not (math.isfinite(limit_ms) and limit_ms >= 0 and size >= 2):
            raise ValueError("Niepoprawne ustawienia synchronizacji.")
        self.limit, self.size = limit_ms / 1000, size
        self.queues = {"color": deque(), "depth": deque()}
        self.last = dict.fromkeys(self.queues, -math.inf)
        self.dropped = dict.fromkeys(self.queues, 0)

    def add(self, kind, time, value):
        """Dodaje klatkę i zwraca gotowe pary ((czas, obraz), (czas, głębia))."""
        if not math.isfinite(time) or time <= self.last[kind]:
            raise ValueError("Czasy klatek muszą rosnąć.")
        self.last[kind] = time
        self.queues[kind].append((time, value))
        pairs = self.match()
        if len(self.queues[kind]) > self.size:  # drugi strumień stoi
            self.drop(kind)
        return pairs

    def finish(self):
        """Pary po ostatniej klatce."""
        pairs = self.match(end=True)
        for kind, queue in self.queues.items():
            while queue:
                self.drop(kind)
        return pairs

    def drop(self, kind):
        self.queues[kind].popleft()
        self.dropped[kind] += 1

    def match(self, end=False):
        color, depth = self.queues["color"], self.queues["depth"]
        pairs = []
        while color and depth:
            old, new = ("color", "depth") if color[0][0] <= depth[0][0] else ("depth", "color")
            first, second = self.queues[old], self.queues[new]
            time = second[0][0]
            if len(first) > 1 and first[1][0] <= time:  # następna klatka jest bliżej
                self.drop(old)
                continue
            if time - first[0][0] > self.limit:
                self.drop(old)
                continue
            if len(first) == 1 and time > first[0][0] and not end:
                break  # może jeszcze przyjść bliższa klatka
            if len(first) > 1 and first[1][0] - time < time - first[0][0]:
                self.drop(old)
                continue
            pairs.append((color.popleft(), depth.popleft()))
        return pairs


def listing(path):
    """Lista „czas nazwa_pliku” w formacie TUM RGB-D."""
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        name = PurePosixPath(parts[-1].strip())
        try:
            time = float(parts[0])
        except ValueError:
            time = math.nan
        if len(parts) != 2 or not math.isfinite(time):
            raise ValueError(f"{path.name}, wiersz {number}: wymagany czas i nazwa pliku.")
        if name.is_absolute() or ".." in name.parts or "\\" in str(name) or ":" in str(name):
            raise ValueError(f"{path.name}, wiersz {number}: plik musi leżeć w folderze zapisu.")
        rows.append((time, path.parent / name))
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{path.name}: czasy klatek muszą rosnąć.")
    return rows


def picture(path, flags):
    try:
        image = cv2.imdecode(np.fromfile(path, np.uint8), flags)
    except (OSError, cv2.error) as exc:
        raise ValueError(f"Nie można odczytać {path.name}.") from exc
    if image is None:
        raise ValueError(f"Nie można odczytać {path.name}.")
    return image


class Recording:
    """Folder z rgb.txt, depth.txt, kamera.json i obrazami. Głębia to PNG 16 bitów."""

    def __init__(self, folder, limit_ms=LIMIT_MS):
        self.folder, self.limit_ms = Path(folder), limit_ms
        try:
            data = json.loads((self.folder / INFO).read_text(encoding="utf-8"))
            if data["version"] != 1:
                raise ValueError("Nieobsługiwana wersja zapisu RGB-D.")
            self.unit = float(data["mm_per_unit"])
            self.rig = Rig(*(Sensor(**data[k]) for k in ("color", "depth")), data["depth_to_color"])
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Niepoprawny plik {INFO}.") from exc
        if not (math.isfinite(self.unit) and self.unit > 0):
            raise ValueError("Skala głębi musi być większa od zera.")
        self.dropped = {}

    def __iter__(self):
        sync = Sync(self.limit_ms)
        rows = [
            (time, kind, path) for kind, name in LISTS.items() for time, path in listing(self.folder / name)
        ]
        for time, kind, path in sorted(rows, key=lambda r: r[:2]):
            yield from map(self.load, sync.add(kind, time, path))
        yield from map(self.load, sync.finish())
        self.dropped = dict(sync.dropped)

    def load(self, pair):
        (color_time, color), (depth_time, depth) = pair
        raw = picture(depth, cv2.IMREAD_UNCHANGED)
        if raw.dtype != np.uint16 or raw.ndim != 2:
            raise ValueError(f"{depth.name}: głębia musi mieć 16 bitów i jeden kanał.")
        image = picture(color, cv2.IMREAD_COLOR)
        return Frame(image, raw.astype(np.float32) * self.unit, self.rig, color_time, depth_time)


def save(folder, rig, colors, depths, mm_per_unit=0.1):
    """Zapisuje strumienie [(czas, obraz)] i [(czas, głębia w mm)] w nowym folderze."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Podaj nowy lub pusty folder.")
    for kind, frames in (("color", colors), ("depth", depths)):
        sub = LISTS[kind].removesuffix(".txt")
        (folder / sub).mkdir(parents=True, exist_ok=True)
        rows = ["# czas [s] plik"]
        for i, (time, image) in enumerate(frames):
            if kind == "depth":
                units = np.rint(np.asarray(image, float) / mm_per_unit)
                if units.max() > 65535:
                    raise ValueError("Głębia nie mieści się w 16 bitach. Zwiększ skalę.")
                image = units.astype(np.uint16)
            name = f"{sub}/{i:05d}.png"
            cv2.imencode(".png", image)[1].tofile(folder / name)
            rows.append(f"{time:.6f} {name}")
        (folder / LISTS[kind]).write_text("\n".join(rows) + "\n", encoding="utf-8")

    def sensor(s):
        return dict(size=list(s.size), matrix=s.matrix.tolist(), distortion=s.distortion.tolist())

    data = dict(
        version=1,
        mm_per_unit=mm_per_unit,
        color=sensor(rig.color),
        depth=sensor(rig.depth),
        depth_to_color=rig.depth_to_color.tolist(),
    )
    (folder / INFO).write_text(json.dumps(data, indent=2), encoding="utf-8")

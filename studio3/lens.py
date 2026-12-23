"""Kalibracja obiektywu planszą ChArUco: pokrycie, mapa błędów, niepewność i walidacja. Bez Qt."""

from dataclasses import asdict, dataclass, field
import math

import cv2
import numpy as np

from .codes import Code
from .faults import Fault
from .vision import Profile

GRID = 8, 6  # pola mapy w poziomie i pionie
FULL = 0.8  # wymagana część pól z narożnikami
TILT = 15.0  # różnica pochyleń ujęć, która rozdziela ogniskową i odległość [°]
MIN_VIEWS = 6
MIN_CORNERS = 12
MAX_RMS = 2.0  # px, jak w kalibracji szachownicą
PARAMETERS = ("fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2", "k3")


@dataclass(frozen=True)
class Board:
    columns: int = 10
    rows: int = 7
    square_mm: float = 25.0
    marker_mm: float = 18.0

    def __post_init__(self):
        if not (4 <= self.columns <= 20 and 4 <= self.rows <= 20 and self.columns * self.rows <= 200):
            raise ValueError("Plansza ma mieć 4–20 pól w obu kierunkach")
        if not (math.isfinite(self.square_mm) and 0 < self.marker_mm < self.square_mm <= 200):
            raise ValueError("Znacznik musi być mniejszy od pola, a pole mieć do 200 mm")

    @property
    def pattern(self):
        words = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
        return cv2.aruco.CharucoBoard((self.columns, self.rows), self.square_mm, self.marker_mm, words)

    @property
    def points(self):
        return np.asarray(self.pattern.getChessboardCorners(), float)

    def image(self, dpi=300):
        """Plansza do druku w skali 1:1 z białym marginesem jednego pola."""
        pixels = round(self.square_mm / 25.4 * dpi)
        return self.pattern.generateImage((self.columns * pixels, self.rows * pixels), marginSize=0)

    def find(self, image):
        """Numery i położenia narożników w obrazie."""
        gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        xy, ids, _, _ = cv2.aruco.CharucoDetector(self.pattern).detectBoard(gray)
        if ids is None or len(ids) < 4:
            return np.zeros(0, int), np.zeros((0, 2))
        return ids.ravel().astype(int), np.asarray(xy, float).reshape(-1, 2)


@dataclass
class View:
    name: str
    ids: np.ndarray
    xy: np.ndarray
    rotation: np.ndarray | None = None
    shift: np.ndarray | None = None
    residuals: np.ndarray | None = None  # zmierzone minus przewidziane [px]


def cells(xy, size, grid=GRID):
    """Numer pola mapy dla każdego punktu: kolumna, wiersz."""
    index = np.floor(np.asarray(xy, float).reshape(-1, 2) / size * grid).astype(int)
    return np.clip(index, 0, np.array(grid) - 1)


def coverage(views, size, grid=GRID):
    """Liczba narożników w każdym polu kadru."""
    counts = np.zeros(grid[::-1], int)
    for view in views:
        for column, row in cells(view.xy, size, grid):
            counts[row, column] += 1
    return counts


def missing(counts):
    """Obszary kadru, w których brakuje narożników w co najmniej połowie pól."""
    names = []
    for part, row in zip(np.array_split(counts, 3), ("górny", "środkowy", "dolny")):
        for piece, column in zip(np.array_split(part, 3, axis=1), ("lewy", "środkowy", "prawy")):
            if np.mean(piece == 0) >= 0.5:
                names.append("środek" if row == column else f"{row} {column}".replace("środkowy", "środek"))
    return names


def tilt(view):
    """Kąt między osią kamery a normalną planszy [°]."""
    return math.degrees(math.acos(min(1.0, abs(float(cv2.Rodrigues(view.rotation)[0][2, 2])))))


@dataclass
class Result:
    size: tuple
    matrix: np.ndarray
    distortion: np.ndarray
    rms: float
    views: list
    covariance: np.ndarray  # parametry w kolejności PARAMETERS
    sigma: float  # odchylenie jednej współrzędnej narożnika [px]
    skipped: list = field(default_factory=list)

    @property
    def counts(self):
        return coverage(self.views, self.size)

    @property
    def covered(self):
        return float(np.mean(self.counts > 0))

    @property
    def warnings(self):
        found = []
        if self.covered < FULL:
            where = ", ".join(missing(self.counts)) or "pojedyncze pola"
            found.append(f"Narożniki są w {self.covered:.0%} pól kadru, potrzeba {FULL:.0%}. Dodaj ujęcia: {where}")
        angles = [tilt(v) for v in self.views]
        if max(angles) - min(angles) < TILT:
            found.append(f"Pochylenia planszy różnią się tylko o {max(angles) - min(angles):.0f}°. Dodaj ujęcia pod kątem")
        return found

    def profile(self, corners=(), **camera):
        return Profile(
            tuple(self.size), list(corners), self.matrix.tolist(), self.distortion.ravel().tolist(), **camera
        )


def project(points, view_rotation, shift, matrix, distortion):
    xy, jacobian = cv2.projectPoints(points, view_rotation, shift, matrix, distortion)
    return xy.reshape(-1, 2), jacobian


def solve(images, board=Board()):
    """images: pary (nazwa, obraz). Zwraca Result albo zgłasza Fault."""
    views, skipped, size = [], [], None
    for name, image in images:
        size = size or tuple(image.shape[1::-1])
        if tuple(image.shape[1::-1]) != size:
            raise Fault(Code.LENS_PHOTO_SIZES)
        ids, xy = board.find(image)
        if len(ids) < MIN_CORNERS:
            skipped.append((name, f"widocznych {len(ids)} narożników"))
        elif any(same(View(name, ids, xy), old) for old in views):
            skipped.append((name, "powtórzone ujęcie"))
        else:
            views.append(View(name, ids, xy))
    if len(views) < MIN_VIEWS:
        raise Fault(Code.LENS_FEW_CHARUCO, count=len(views), need=MIN_VIEWS)
    return estimate(views, size, board, skipped)


def estimate(views, size, board=Board(), skipped=()):
    """Parametry obiektywu z rozpoznanych narożników."""
    world = board.points
    rms, matrix, distortion, rotations, shifts = cv2.calibrateCamera(
        [world[v.ids].astype(np.float32) for v in views], [v.xy.astype(np.float32) for v in views], size, None, None
    )
    if not math.isfinite(rms) or rms > MAX_RMS:
        raise Fault(Code.LENS_ERROR)
    normal, total, count = np.zeros((9, 9)), 0.0, 0
    for view, rotation, shift in zip(views, rotations, shifts):
        view.rotation, view.shift = rotation, shift
        expected, jacobian = project(world[view.ids], rotation, shift, matrix, distortion)
        view.residuals = view.xy - expected
        pose, lens = jacobian[:, :6], jacobian[:, 6:15]
        # Położenie planszy w każdym ujęciu jest niewiadomą, więc eliminujemy je z układu.
        normal += lens.T @ lens - lens.T @ pose @ np.linalg.solve(pose.T @ pose, pose.T @ lens)
        total += float((view.residuals**2).sum())
        count += len(view.ids)
    sigma = math.sqrt(total / max(1, 2 * count - 9 - 6 * len(views)))
    return Result(size, matrix, distortion, float(rms), views, sigma**2 * np.linalg.inv(normal), sigma, list(skipped))


def same(view, other):
    """Prawie identyczne ujęcie nie wnosi nowych danych."""
    both, a, b = np.intersect1d(view.ids, other.ids, return_indices=True)
    return len(both) >= 0.9 * max(len(view.ids), len(other.ids)) and float(
        np.mean(np.linalg.norm(view.xy[a] - other.xy[b], axis=1))
    ) <= 3


def error_map(views, size, grid=GRID):
    """Błąd średniokwadratowy i średnie przesunięcie w każdym polu [px]. NaN oznacza brak danych."""
    points = np.concatenate([v.xy for v in views])
    gaps = np.concatenate([v.residuals for v in views])
    index = cells(points, size, grid)
    rms, shift = np.full(grid[::-1], np.nan), np.full((*grid[::-1], 2), np.nan)
    for row in range(grid[1]):
        for column in range(grid[0]):
            chosen = gaps[(index == (column, row)).all(axis=1)]
            if len(chosen):
                rms[row, column] = math.sqrt((chosen**2).sum(1).mean())
                shift[row, column] = chosen.mean(0)
    return rms, shift


def heatmap(rms, shift, size):
    """Obraz mapy: ciemniejsze pole oznacza większy błąd, strzałka średnie przesunięcie × 100."""
    width = 960
    height = round(width * size[1] / size[0])
    image = np.full((height + 46, width, 3), 255, np.uint8)
    rows, columns = rms.shape
    top = max(float(np.nanmax(rms)), 1e-6)
    light, dark = np.array([253, 238, 222]), np.array([130, 62, 14])  # BGR, jeden odcień
    for r in range(rows):
        for c in range(columns):
            a = np.array([c * width // columns, r * height // rows])
            b = np.array([(c + 1) * width // columns, (r + 1) * height // rows])
            value = rms[r, c]
            if np.isnan(value):
                cv2.rectangle(image, a.tolist(), (b - 2).tolist(), (205, 205, 205), 1)
                cv2.putText(image, "brak", (a + [10, 26]).tolist(), 0, 0.55, (110, 110, 110), 1, cv2.LINE_AA)
                continue
            share = value / top
            cv2.rectangle(image, a.tolist(), (b - 2).tolist(), (light + share * (dark - light)).tolist(), -1)
            ink = (255, 255, 255) if share > 0.5 else (30, 30, 30)
            cv2.putText(image, f"{value:.2f}", (a + [10, 26]).tolist(), 0, 0.6, ink, 1, cv2.LINE_AA)
            middle = (a + b) / 2 + [0, 10]
            tip = middle + np.clip(shift[r, c] * 100, -45, 45)
            cv2.arrowedLine(image, np.rint(middle).astype(int).tolist(), np.rint(tip).astype(int).tolist(), ink, 2, cv2.LINE_AA, tipLength=0.3)
    text = "RMS [px], strzalka: srednie przesuniecie x100"  # czcionka OpenCV nie ma polskich liter
    cv2.putText(image, text, (10, height + 30), 0, 0.6, (30, 30, 30), 1, cv2.LINE_AA)
    return image


@dataclass(frozen=True)
class Plane:
    """Płaszczyzna w układzie kamery, wyznaczona z punktów o znanym położeniu [mm]."""

    rotation: np.ndarray
    shift: np.ndarray
    points: np.ndarray
    matrix: np.ndarray
    distortion: np.ndarray

    @classmethod
    def fit(cls, points, xy, matrix, distortion):
        points = np.asarray(points, float)
        if points.shape[1] == 2:
            points = np.column_stack([points, np.zeros(len(points))])
        ok, rotation, shift = cv2.solvePnP(points, np.asarray(xy, float), matrix, distortion)
        if not ok:
            raise ValueError("Nie udało się wyznaczyć położenia płaszczyzny")
        return cls(rotation, shift, points, np.asarray(matrix, float), np.asarray(distortion, float))

    def locate(self, xy, height=0.0):
        """Punkty płaszczyzny Z = height widoczne w pikselach xy [mm]."""
        xy = np.asarray(xy, float).reshape(-1, 1, 2)
        rays = cv2.undistortPoints(xy, self.matrix, self.distortion).reshape(-1, 2)
        turn = cv2.Rodrigues(self.rotation)[0]
        rays = np.column_stack([rays, np.ones(len(rays))]) @ turn
        eye = -turn.T @ self.shift.ravel()
        return (eye + ((height - eye[2]) / rays[:, 2])[:, None] * rays)[:, :2]

    def uncertainty(self, places, sigma, covariance, height=0.0):
        """Odchylenie standardowe położenia wzdłuż najgorszego kierunku [mm].

        Uwzględnia szum narożników płaszczyzny, szum mierzonego punktu i niepewność obiektywu.
        """
        places = np.asarray(places, float).reshape(-1, 2)
        places = np.column_stack([places, np.full(len(places), float(height))])
        _, jacobian = project(self.points, self.rotation, self.shift, self.matrix, self.distortion)
        pose, lens = jacobian[:, :6], jacobian[:, 6:15]
        inverse = np.linalg.inv(pose.T @ pose)
        # Błąd obiektywu przesuwa też wyznaczoną płaszczyznę, co częściowo go znosi.
        follow = -inverse @ pose.T @ lens
        result = []
        for place in places:
            _, near = project(place[None], self.rotation, self.shift, self.matrix, self.distortion)
            a, b = near[:, :6], near[:, 6:15]
            turn = cv2.Rodrigues(self.rotation)[0]
            scale = np.linalg.inv(a[:, 3:6] @ turn[:, :2])  # mm na piksel
            effect = b + a @ follow
            pixels = sigma**2 * (np.eye(2) + a @ inverse @ a.T) + effect @ covariance @ effect.T
            result.append(math.sqrt(max(np.linalg.eigvalsh(scale @ pixels @ scale.T))))
        return np.array(result)


@dataclass(frozen=True)
class Check:
    name: str
    control: int  # liczba punktów kontrolnych
    rms_px: float
    max_px: float
    rms_mm: float
    max_mm: float


def validate(images, profile, board=Board()):
    """Zdjęcia spoza kalibracji: połowa narożników ustala planszę, druga sprawdza błąd."""
    matrix, distortion = np.asarray(profile.matrix, float), np.asarray(profile.distortion, float)
    result = []
    for name, image in images:
        profile.validate(image.shape[1::-1])
        ids, xy = board.find(image)
        if len(ids) < MIN_CORNERS:
            raise ValueError(f"{name}: widocznych tylko {len(ids)} narożników")
        columns = board.columns - 1
        known = (ids % columns + ids // columns) % 2 == 0
        world = board.points[ids]
        plane = Plane.fit(world[known], xy[known], matrix, distortion)
        control = world[~known]
        expected, _ = project(control, plane.rotation, plane.shift, matrix, distortion)
        pixels = np.linalg.norm(expected - xy[~known], axis=1)
        gaps = np.linalg.norm(plane.locate(xy[~known]) - control[:, :2], axis=1)
        result.append(
            Check(name, len(control), float(np.sqrt(np.mean(pixels**2))), float(pixels.max()),
                  float(np.sqrt(np.mean(gaps**2))), float(gaps.max()))
        )
    return result


def summary(result):
    """Wyniki do zapisu w JSON."""
    rms, shift = error_map(result.views, result.size)
    return dict(
        rozmiar=list(result.size),
        rms_px=result.rms,
        sigma_px=result.sigma,
        macierz=result.matrix.tolist(),
        dystorsja=result.distortion.ravel().tolist(),
        parametry=list(PARAMETERS),
        kowariancja=result.covariance.tolist(),
        odchylenia=dict(zip(PARAMETERS, np.sqrt(np.diag(result.covariance)).tolist())),
        pokrycie=result.covered,
        narozniki=result.counts.tolist(),
        blad_px=[[None if np.isnan(v) else float(v) for v in row] for row in rms],
        przesuniecie_px=[[None if np.isnan(v[0]) else v.tolist() for v in row] for row in shift],
        ujecia=[dict(nazwa=v.name, narozniki=len(v.ids), pochylenie_deg=tilt(v),
                     rms_px=float(np.sqrt((v.residuals**2).sum(1).mean()))) for v in result.views],
        pominiete=[dict(nazwa=n, powod=p) for n, p in result.skipped],
        uwagi=result.warnings,
    )


def describe(board):
    return asdict(board)

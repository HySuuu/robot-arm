"""Jasne plamy na ciemnym tle: pewne klocki, rozdzielone styki i niepewne obrysy.

Styki klocków Jenga nie zostawiają przewężenia, więc samo distance transform ich nie dzieli.
Plama jest dzielona tylko wtedy, gdy pokrywa ją dokładnie jeden układ prostokątów o wymiarach klocka.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from host.config import BLOCK
from host.stand import MAT
from host.vision.exhibit import rectify

SCALE = 2  # px na mm w obrazie maty
LOOSE = 12, 8  # odchyłka długości i szerokości pojedynczego klocka [px]
FILL = 0.88  # część prostokąta zajęta przez obrys
CONTRAST = 25  # różnica jasności klocka i tła obok krawędzi
SMALL_MM2 = 200  # mniejsze plamy to szum
THIN_MM = 8  # cieńsze paski przy krawędzi to brzeg płyty
MOST = 5  # największa liczba stykających się klocków w jednej plamie
INSIDE = 0.90  # część próbowanego klocka, która musi leżeć na plamie
ERROR = 0.12  # niezgodność podziału z plamą jako część jednego klocka

SHAPE = "nie pasuje do klocka"
TOUCH = "nie da się jednoznacznie rozdzielić"
EDGE = "przy krawędzi pola"
FAINT = "za mały kontrast"


@dataclass(frozen=True)
class Face:
    """Górna ściana klocka [mm]. pewność 0–1 wynika z wymiarów, wypełnienia i kontrastu."""

    x: float
    y: float
    yaw: float
    confidence: float
    split: bool = False


@dataclass(frozen=True)
class Doubt:
    x: float
    y: float
    length: float
    width: float
    yaw: float
    reason: str


def box(rect):
    return cv2.boxPoints(rect)


def paint(shape, points):
    mask = np.zeros(shape, np.uint8)
    cv2.fillConvexPoly(mask, np.rint(points).astype(np.int32), 1)
    return mask


def rectangle(corner, along, across):
    """Prostokąt o rogu corner i bokach along, across jako wynik minAreaRect."""
    return np.array([corner, corner + along, corner + along + across, corner + across], np.float32)


def options(mask, face):
    """Dla rogu plamy z najmniejszą liczbą możliwości: klocki, które mogą go zajmować."""
    best = None
    for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
        if cv2.contourArea(contour) < face[1] ** 2 / 4:
            continue
        points = cv2.approxPolyDP(contour, 4, True)[:, 0].astype(float)
        for i, p in enumerate(points):
            a, b = points[i - 1] - p, points[(i + 1) % len(points)] - p
            la, lb = np.hypot(*a), np.hypot(*b)
            # Zewnętrzny obrys w OpenCV ma dodatni iloczyn w wypukłych rogach.
            if a[0] * b[1] - a[1] * b[0] <= 0 or abs(a @ b) > 0.26 * la * lb or min(la, lb) < 12:
                continue
            # Kierunek dłuższego boku jest dokładniejszy.
            u = a / la if la >= lb else b / lb
            v = np.array([-u[1], u[0]])
            v = v if v @ (b if la >= lb else a) > 0 else -v
            found = []
            for along, across in ((face[0] * u, face[1] * v), (face[1] * u, face[0] * v)):
                points4 = rectangle(p, along, across)
                piece = paint(mask.shape, points4)
                if np.count_nonzero(piece & mask) >= INSIDE * np.count_nonzero(piece):
                    found.append((points4, piece))
            # Róg bez możliwości to zwykle ślad styku. Resztę sprawdza pokrycie całej plamy.
            if found and (best is None or len(found) < len(best)):
                best = found
    return best or []


def layouts(mask, count, face, limit=2):
    """Różne układy count klocków pokrywające plamę. Kończy po limit układach."""
    if count == 0:
        left = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        return [[]] if np.count_nonzero(left) < 0.04 * face[0] * face[1] else []
    found = []
    for points, piece in options(mask, face):
        rest = mask & ~cv2.dilate(piece, np.ones((3, 3), np.uint8))
        rest = cv2.morphologyEx(rest, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        for tail in layouts(rest, count - 1, face, limit):
            found.append([points, *tail])
            if len(found) >= limit:
                return found
    return found


def fit(mask, pieces, face):
    """Dopasowuje położenia i kąty tak, żeby suma klocków pokryła plamę."""
    rows = np.array([[*p.mean(axis=0), *(np.degrees(np.arctan2(*(p[1] - p[0])[::-1])),)] for p in pieces])
    sizes = [(np.hypot(*(p[1] - p[0])), np.hypot(*(p[2] - p[1]))) for p in pieces]

    def draw(rows):
        total = np.zeros(mask.shape, np.uint8)
        for (x, y, turn), size in zip(rows, sizes):
            total += paint(mask.shape, box(((x, y), size, turn)))
        return total

    def error(total):
        # Nakładanie się klocków liczy się tak samo jak niepokryta plama.
        return int(np.abs(total.astype(int) - mask).sum())

    best = error(draw(rows))
    for step in (np.array([2, 2, 2.0]), np.array([1, 1, 0.7]), np.array([0.5, 0.5, 0.3])):
        for _ in range(25):
            before = best
            for i in range(len(rows)):
                for axis in range(3):
                    for sign in (1, -1):
                        trial = rows.copy()
                        trial[i, axis] += sign * step[axis]
                        value = error(draw(trial))
                        if value < best:
                            best, rows = value, trial
            if best == before:
                break
    rects = [((x, y), size, turn) for (x, y, turn), size in zip(rows, sizes)]
    return rects, best / (face[0] * face[1])


def separate(mask, face):
    """Prostokąty stykających się klocków albo None, gdy podział nie jest jednoznaczny.

    Bez pozycji kamery klocki wydają się o kilka procent większe lub mniejsze, stąd trzy skale.
    """
    for scale in (1, 1.03, 0.97):
        size = tuple(round(v / scale) for v in mask.shape[::-1])
        found = divide(mask if scale == 1 else cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST), face)
        if found is None:
            return None
        if found:
            return [((x * scale, y * scale), (w * scale, h * scale), turn) for (x, y), (w, h), turn in found]
    return None


def divide(mask, face):
    """Jeden pewny układ, pusta lista bez dopasowania albo None przy kilku możliwych układach."""
    count = round(np.count_nonzero(mask) / (face[0] * face[1]))
    if not 2 <= count <= MOST:
        return []
    padded = cv2.copyMakeBorder(mask, 8, 8, 8, 8, cv2.BORDER_CONSTANT)
    found = layouts(padded, count, face)
    if len(found) != 1:
        return None if found else []
    rects, error = fit(padded, found[0], face)
    if error > ERROR:
        return []
    return [((x - 8, y - 8), size, turn) for (x, y), size, turn in rects]


def direction(size, angle):
    return (-(angle if size[0] >= size[1] else angle + 90)) % 180


def step_at_edge(gray, rect):
    """Różnica mediany jasności wewnątrz i tuż na zewnątrz prostokąta."""
    (x, y), (w, h), angle = rect
    reach = int(np.hypot(w, h) / 2) + 14
    left, top = max(0, int(x) - reach), max(0, int(y) - reach)
    part = gray[top : int(y) + reach, left : int(x) + reach]
    masks = [paint(part.shape, box(((x - left, y - top), (w + d, h + d), angle))) for d in (-8, 8, 20)]
    inside, outside = part[masks[0] > 0], part[(masks[2] > 0) & (masks[1] == 0)]
    if not len(inside) or not len(outside):
        return 0.0
    # Dolny kwartyl otoczenia pomija sąsiednie klocki.
    return float(np.median(inside) - np.percentile(outside, 25))


def confidence(rect, fill, contrast, face):
    small, large = sorted(rect[1])
    size = 1 - max(abs(small - face[1]) / 8, abs(large - face[0]) / 12)
    return float(np.clip(min(size, (fill - FILL) / (1 - FILL), contrast / 80), 0, 1))


def read(mat, *, origin=MAT, size=BLOCK):
    """Pewne klocki i niepewne obrysy na macie po korekcji. origin to lewy górny róg [mm]."""
    ox, oy = origin
    face = SCALE * size.length_mm, SCALE * size.width_mm
    lengths, widths = [(f - LOOSE[i], f + LOOSE[i]) for i, f in enumerate(face)]
    gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 1, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    height, width = mask.shape
    faces, doubts = [], []

    def place(rect):
        (x, y), size, angle = rect
        return float(ox + x / SCALE), float(oy - y / SCALE), float(direction(size, angle))

    def doubt(rect, reason):
        small, large = sorted(v / SCALE for v in rect[1])
        x, y, yaw = place(rect)
        doubts.append(Doubt(x, y, large, small, yaw, reason))

    contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    for contour, link in zip(contours, tree[0] if len(contours) else []):
        if link[3] >= 0:  # brzeg otworu, plama w otworze ma własny obrys
            continue
        area = cv2.contourArea(contour)
        rect = cv2.minAreaRect(contour)
        (w, h) = rect[1]
        small, large = sorted((w, h))
        if area < SMALL_MM2 * SCALE**2 or small < THIN_MM * SCALE:
            continue
        corners = box(rect)
        inside = corners.min() >= 1 and (corners.max(axis=0) <= (width - 2, height - 2)).all()
        single = widths[0] <= small <= widths[1] and lengths[0] <= large <= lengths[1] and area > FILL * w * h
        if single and inside:
            pieces, fill = [rect], area / (w * h)
        elif contour.min() < 1 or contour[:, 0, 0].max() > width - 2 or contour[:, 0, 1].max() > height - 2:
            doubt(rect, EDGE)
            continue
        else:
            x, y, cw, ch = cv2.boundingRect(contour)
            blob = np.zeros((ch, cw), np.uint8)
            cv2.drawContours(blob, [contour], -1, 1, -1, offset=(-x, -y))
            # Zostają duże otwory, a znikają refleksy i sęki w klocku.
            blob &= cv2.morphologyEx(mask[y : y + ch, x : x + cw], cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
            pieces = separate(blob, face)
            if pieces is None:
                doubt(rect, TOUCH if area > 1.5 * face[0] * face[1] else SHAPE)
                continue
            pieces = [((px + x, py + y), size, angle) for (px, py), size, angle in pieces]
            fill = 1.0
        for piece in pieces:
            contrast = step_at_edge(gray, piece)
            if contrast < CONTRAST:
                doubt(piece, FAINT)
                continue
            faces.append(Face(*place(piece), confidence(piece, fill, contrast, face), len(pieces) > 1))
    return sorted(faces, key=lambda f: (f.y, f.x)), doubts


def survey(image, corners, *, wide=False, size=BLOCK):
    """Klocki, niepewne obrysy i obraz maty po korekcji perspektywy."""
    mat = rectify(image, corners, wide=wide)
    faces, doubts = read(mat, origin=(0, mat.shape[0] / 4) if wide else MAT, size=size)
    return faces, doubts, mat

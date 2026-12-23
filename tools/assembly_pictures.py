"""Rysunki kroków montażu R2 z plików STL i modelu osprzętu.

python -m tools.assembly_pictures docs/img
"""

import argparse
from dataclasses import dataclass
import math
from pathlib import Path

import cv2
import numpy as np

from host import stand
from host.config import load_config
from host.config.fitting import opening
from host.config.models import MOUNT_MM
from host.simulation.assembly import SEAT_MM, assembly, mesh, rotation, spring_meshes
from host.simulation.hardware_view import hardware, roller
from tools.drawing import fit, place, shaded, view

SIZE = 1500, 1050
GREY = (214, 211, 208)
PART = (236, 190, 122)
SECOND = (140, 200, 250)
METAL = (170, 160, 152)
SERVO = (96, 82, 74)
RED = (205, 38, 38)
INK = (28, 32, 38)
X, Y, Z = np.eye(3)


def screw(at, way, length, head=(2.75, 3), shaft=1.5):
    """Śruba z łbem w punkcie at. way wskazuje, dokąd wchodzi trzpień."""
    w = np.asarray(way, float) / np.linalg.norm(way)
    u = np.cross(w, X if abs(w[0]) < 0.9 else Y)
    u /= np.linalg.norm(u)
    mat = np.stack((u, np.cross(w, u), w), 1)
    body = roller(np.asarray(at, float), mat, [0, 0, 0], shaft, length, None, n=16)[0]
    top = roller(np.asarray(at, float), mat, [0, 0, -head[1]], head[0], head[1], None, n=24)[0]
    return np.concatenate((body, top))


def countersunk(at, way, length):
    w = np.asarray(way, float)
    tip = screw(at, way, length, head=(4, 0.01), shaft=2)
    cone = roller(np.zeros(3), np.eye(3), [0, 0, 0], 1, 1, None, n=24)[0]
    radius = np.where(cone[:, :, 2:] < 0.5, 4.0, 2.0)
    cone = np.concatenate((cone[:, :, :2] * radius, cone[:, :, 2:] * 2.3 * w[2]), 2) + np.asarray(at)
    return np.concatenate((tip, cone))


def nut(at, way, size=3):
    w = np.asarray(way, float) / np.linalg.norm(way)
    u = np.cross(w, X if abs(w[0]) < 0.9 else Y)
    u /= np.linalg.norm(u)
    r, h = {3: (3.1, 2.4), 4: (4.0, 3.2)}[size]
    return roller(np.asarray(at, float), np.stack((u, np.cross(w, u), w), 1), [0, 0, 0], r, h, None, n=6)[0]


@dataclass
class Item:
    """Element kroku odsunięty o away od swojego miejsca. anchor to punkt strzałki i podpisu."""

    label: str
    meshes: list
    color: tuple = PART
    away: tuple = (0, 0, 0)
    anchor: tuple | None = None
    arrow: bool = True

    @property
    def points(self):
        return np.concatenate([np.reshape(m, (-1, 3, 3)) for m in self.meshes])

    @property
    def middle(self):
        if self.anchor is not None:
            return np.asarray(self.anchor, float)
        # Przy kilku jednakowych częściach wskazujemy ostatnią.
        flat = np.reshape(self.meshes[-1] if self.label[:1].isdigit() else self.points, (-1, 3))
        return (flat.min(0) + flat.max(0)) / 2


@dataclass
class Step:
    name: str
    title: str
    items: list
    camera: tuple = (-50, 28)


class Model:
    """Części ramienia w układzie wybranego ogniwa, żeby każdy rysunek był prosty."""

    def __init__(self, cfg, finger=None, angles=None):
        self.parts, _, _ = assembly(angles or cfg.rest_angles, cfg, finger)
        frames = self.parts.frames
        self.gear = {k: v[0] for k, v in hardware(frames, True, finger).items()}
        self.gear.update({k: v[0] for k, v in spring_meshes(frames).items()})
        base, links, grip, _ = frames
        self.frames = {
            "swiat": (np.zeros(3), np.eye(3)),
            "wieza": (links[0][0], base),
            "ramie": links[0],
            "przedramie": links[1],
            "nadgarstek": links[2],
            "chwytak": (links[2][0], grip),
        }

    def get(self, frame, *names):
        origin, axes = self.frames[frame]
        found = []
        for name in names:
            pool = self.parts if name in self.parts else self.gear
            keys = [name] if name in pool else [k for k in pool if k.startswith(name)]
            if not keys:
                raise KeyError(name)
            found += [((pool[k].reshape(-1, 3) - origin) @ axes).reshape(-1, 3, 3) for k in keys]
        return found


def ears(y_ear, y_nut):
    """Śruby i nakrętki uszu serwa w ścianie wieży. Wieża ma oś przegubu w (0, 0)."""
    spots = [(x, z) for x in (-34.85, 14.35) for z in (-5, 5)]
    return (
        [screw([x, y_ear, z], -Y, 12) for x, z in spots],
        [nut([x, y_nut, z], Y) for x, z in spots],
    )


def joint(m, frame, link, servo, pin):
    """Bark, łokieć i nadgarstek mają ten sam układ: wieża, widełki, serwo i czop."""
    tower = {"wieza": "obrotnica", "ramie": "ramie", "przedramie": "przedramie"}[frame]
    # Wieża kolejnego ogniwa leży na jego końcu, a układ rysunku zaczyna się w jego osi.
    reach = {"wieza": 0.0, "ramie": 200.0, "przedramie": 180.0}[frame]
    at = np.array([reach, 0, 0])
    screws, nuts = ears(18.2, 10.5)
    shift = [np.add(s, at) for s in screws], [np.add(n, at) for n in nuts]
    lift = (0, 0, 150) if frame == "wieza" else (105, 0, 0)
    body = [f"{servo}_{part}" for part in ("LF20MG", "MG946R") if any(k == f"{servo}_{part}" for k in m.gear)]
    return [
        Item(tower, m.get(frame, tower), GREY),
        Item(link, m.get(frame, link), PART, lift),
        Item(
            body[0].split("_")[1].replace("20MG", "-20MG"),
            m.get(frame, body[0], f"{servo}_uszy", f"{servo}_piasta", f"{servo}_wal"),
            SERVO,
            (0, 78, 0),
        ),
        Item("4× M3×12", shift[0], METAL, (0, 118, 0)),
        Item("4× nakrętka M3 od środka", shift[1], METAL, (0, -13, 0), arrow=False),
        Item(pin[0], m.get(frame, pin[1]), SECOND, (0, -48, 0)),
        Item("M3×25 i nakrętka", [screw(at + [0, -42.8, 0], Y, 25)], METAL, (0, -92, 0)),
    ]


def steps(cfg):
    m = Model(cfg)
    # Bark, łokieć i nadgarstek na rysunkach są wyprostowane.
    flat = Model(cfg, angles=(90, 0, 0, 90, 90, cfg.rest_angles[5]))
    high = stand.THICK
    holes = [(x, y) for x, y in stand.HOLES]
    lid = [(62, 62), (62, -62), (-62, -62), (25, 62)]
    out = []
    out.append(
        Step(
            "r2_01_plyta",
            "Skrzynka na płycie",
            [
                Item("płyta 340 × 340 × 7 mm", m.get("swiat", "platforma")[:1], GREY),
                Item("podstawa_dol", m.get("swiat", "podstawa_dol"), PART, (0, 0, 62)),
                Item(
                    "4× M4×10 z podkładką",
                    [screw([x, y, high + 3.8], -Z, 10, (3.5, 4), 2) for x, y in holes]
                    + [
                        roller(np.array([x, y, high + 3]), np.eye(3), [0, 0, 0], 4.5, 0.8, None)[0]
                        for x, y in holes
                    ],
                    METAL,
                    (0, 0, 135),
                ),
            ],
            (-62, 30),
        )
    )
    top = high + 57
    out.append(
        Step(
            "r2_02_serwo_podstawy",
            "Serwo podstawy w pokrywie",
            [
                Item("podstawa_pokrywa", m.get("swiat", "podstawa_pokrywa"), PART),
                Item(
                    "MG946R",
                    m.get("swiat", "servo0_MG946R", "servo0_uszy", "servo0_piasta", "servo0_wal"),
                    SERVO,
                    (0, 0, 62),
                ),
                Item(
                    "4× M3×12",
                    [screw([x, y, top + 2.7], -Z, 12) for x in (-34.85, 14.35) for y in (-5, 5)],
                    METAL,
                    (0, 0, 92),
                ),
                Item(
                    "4× nakrętka M3 od spodu",
                    [nut([x, y, top - 5], Z) for x in (-34.85, 14.35) for y in (-5, 5)],
                    METAL,
                    (0, 0, -42),
                ),
            ],
            (-60, 24),
        )
    )
    disc = high + 70.2
    m4 = [(x, y) for x in (-13, 8) for y in (-45, 45)]
    out.append(
        Step(
            "r2_03_obrotnica",
            "Pokrywa i obrotnica",
            [
                Item("podstawa_dol", m.get("swiat", "podstawa_dol"), GREY),
                Item(
                    "podstawa_pokrywa z serwem",
                    m.get(
                        "swiat",
                        "podstawa_pokrywa",
                        "servo0_MG946R",
                        "servo0_uszy",
                        "servo0_piasta",
                        "servo0_wal",
                    ),
                    PART,
                    (0, 0, 48),
                ),
                Item("4× M3×10", [screw([x, y, top], -Z, 10) for x, y in lid], METAL, (0, 0, 78)),
                Item("obrotnica z wklejonym orczykiem", m.get("swiat", "obrotnica"), SECOND, (0, 0, 112)),
                Item(
                    "4× M4×20 stożkowa od spodu",
                    [countersunk([x, y, disc], Z, 20) for x, y in m4],
                    METAL,
                    (0, 0, 78),
                    arrow=False,
                ),
                Item("śruba centralna serwa", [screw([0, 0, disc + 7], -Z, 8)], METAL, (0, 0, 205)),
            ],
            (-60, 14),
        )
    )
    shoulder = joint(flat, "wieza", "ramie", "servo1", ("czop_lozysko i łożysko 608", "czop0"))
    out.append(Step("r2_04_bark", "Bark", shoulder, (-58, 24)))
    out.append(
        Step(
            "r2_05_wsporniki",
            "Wsporniki sprężyn",
            [
                Item("obrotnica", m.get("wieza", "obrotnica"), GREY),
                Item("wspornik_A", m.get("wieza", "wspornik_A"), PART, (0, 0, 62)),
                Item("wspornik_B", m.get("wieza", "wspornik_B"), PART, (0, 0, 62)),
                Item(
                    "4× M4×20 stożkowa,\nwłożone w kroku 3",
                    [countersunk([x, y, -39], Z, 20) for x, y in m4],
                    METAL,
                    (0, 0, 0),
                    arrow=False,
                ),
                Item("4× nakrętka M4", [nut([x, y, -24], Z, 4) for x, y in m4], METAL, (0, 0, 118)),
            ],
            (-60, 24),
        )
    )
    out.append(
        Step(
            "r2_06_lokiec",
            "Łokieć",
            joint(flat, "ramie", "przedramie", "servo2", ("czop", "czop1")),
            (-58, 26),
        )
    )
    out.append(
        Step(
            "r2_07_nadgarstek",
            "Nadgarstek",
            joint(flat, "przedramie", "nadgarstek", "servo3", ("czop", "czop2")),
            (-58, 26),
        )
    )
    out.append(
        Step(
            "r2_08_obrot",
            "Obrót i gniazdo szybkozłącza",
            [
                Item("nadgarstek", m.get("nadgarstek", "nadgarstek"), GREY),
                Item(
                    "MG-90S",
                    m.get("nadgarstek", "servo4_MG90S", "servo4_uszy", "servo4_piasta", "servo4_wal"),
                    SERVO,
                    (48, 0, 0),
                ),
                Item(
                    "2 wkręty uszu",
                    [screw([50.5, y, 0], -X, 7, (1.7, 1.4), 0.9) for y in (-19.3, 8.5)],
                    METAL,
                    (72, 0, 0),
                ),
                Item(
                    "gniazdo_nadgarstka\nz wklejonym orczykiem",
                    m.get("nadgarstek", "gniazdo_nadgarstka"),
                    PART,
                    (92, 0, 0),
                ),
                Item("śruba centralna serwa", [screw([63.5, 0, 0], -X, 6, (2, 1.5), 1)], METAL, (150, 0, 0)),
            ],
            (-42, 24),
        )
    )
    out.append(
        Step(
            "r2_09_adapter",
            "Adapter Jengi na bazie chwytaka",
            [
                Item("chwytak_baza", m.get("chwytak", "chwytak_baza"), PART),
                Item("adapter_Jenga", m.get("chwytak", "adapter_Jenga"), SECOND, (-48, 0, 0)),
                Item("M3×16", [screw([SEAT_MM + 3.45, 0, 0], X, 16)], METAL, (-82, 0, 0)),
                Item("nakrętka M3 z podkładką", [nut([SEAT_MM + 16.8, 0, 0], X)], METAL, (30, 0, 0)),
            ],
            (-125, 30),
        )
    )
    out.append(
        Step(
            "r2_10_chwytak",
            "Serwo, listwy i zębatka",
            [
                Item("chwytak_baza", m.get("chwytak", "chwytak_baza"), GREY),
                Item(
                    "MG-90S",
                    m.get("chwytak", "servo5_MG90S", "servo5_uszy", "servo5_piasta", "servo5_wal"),
                    SERVO,
                    (0, 0, 48),
                ),
                Item("listwa_przednia", m.get("chwytak", "listwa_przednia"), PART, (0, -78, 0)),
                Item("listwa_tylna", m.get("chwytak", "listwa_tylna"), PART, (0, 78, 0)),
                Item("zebatka z orczykiem", m.get("chwytak", "zebatka"), SECOND, (0, 0, 92)),
                Item(
                    "śruba centralna serwa", [screw([108.85, 0, 21], -Z, 8, (2, 1.5), 1)], METAL, (0, 0, 118)
                ),
            ],
            (-40, 34),
        )
    )
    jaws = jaw_holes("szczeka_przednia", -1, cfg) + jaw_holes("szczeka_tylna", 1, cfg)
    out.append(
        Step(
            "r2_11_szczeki",
            "Szczęki",
            [
                Item(
                    "chwytak z listwami",
                    m.get("chwytak", "chwytak_baza", "listwa_przednia", "listwa_tylna", "zebatka"),
                    GREY,
                ),
                Item("szczeka_przednia", m.get("chwytak", "szczeka_przednia"), PART, (0, 0, 52)),
                Item("szczeka_tylna", m.get("chwytak", "szczeka_tylna"), PART, (0, 0, 52)),
                Item("4× M3×10", [screw(p, -Z, 10) for p in jaws], METAL, (0, 0, 92)),
            ],
            (-40, 34),
        )
    )
    lock = [30.0, -30.0]
    out.append(
        Step(
            "r2_12_szybkozlacze",
            "Szybkozłącze",
            [
                Item("nadgarstek z gniazdem", m.get("chwytak", "nadgarstek", "gniazdo_nadgarstka"), GREY),
                Item(
                    "chwytak z adapterem",
                    m.get(
                        "chwytak",
                        "adapter_Jenga",
                        "chwytak_baza",
                        "listwa_przednia",
                        "listwa_tylna",
                        "zebatka",
                        "szczeka_przednia",
                        "szczeka_tylna",
                    ),
                    PART,
                    (0, 0, 92),
                    anchor=(SEAT_MM + 3, 0, 0),
                ),
                Item("M3×18 od strony nadgarstka", [screw([63.5, 0, lock[1]], X, 18)], METAL, (-52, 0, 0)),
                Item(
                    "pokretlo_blokady z nakrętką M3", m.get("chwytak", "pokretlo_blokady"), SECOND, (45, 0, 0)
                ),
            ],
            (-38, 16),
        )
    )
    a = Model(cfg, 11)
    pivots = finger_pivots(11)
    out.append(
        Step(
            "r2_13_adaptacyjny",
            "Chwytak adaptacyjny",
            [
                Item("korpus_adaptacyjny", a.get("chwytak", "korpus_adaptacyjny"), GREY),
                Item(
                    "MG-90S",
                    a.get("chwytak", "servo5_MG90S", "servo5_uszy", "servo5_piasta", "servo5_wal"),
                    SERVO,
                    (0, 0, 48),
                ),
                Item("palec_napedowy z orczykiem", a.get("chwytak", "palec_napedowy"), PART, (0, 0, -52)),
                Item("palec_bierny", a.get("chwytak", "palec_bierny"), SECOND, (0, 0, -52)),
                Item("stopka_A", a.get("chwytak", "stopka_A"), PART, (35, 0, -52), arrow=False),
                Item("stopka_B", a.get("chwytak", "stopka_B"), SECOND, (35, 0, -52), arrow=False),
                Item("oś M3 palca, długość z przymiarki", [screw(pivots[0], Z, 20)], METAL, (0, 0, -92)),
                Item(
                    "2 osie M3 stopek",
                    [screw(p, Z, 20) for p in pivots[1:]],
                    METAL,
                    (35, 0, -80),
                    arrow=False,
                ),
            ],
            (-48, 22),
        )
    )
    rod = m.get("wieza", "pret")[0].reshape(-1, 3)
    rod = tuple(rod[rod[:, 1].argmin()])
    out.append(
        Step(
            "r2_14_sprezyny",
            "Para sprężyn",
            [
                Item(
                    "obrotnica, wsporniki i ramię",
                    m.get("wieza", "obrotnica", "wspornik_A", "wspornik_B", "ramie", "servo1_LF20MG"),
                    GREY,
                ),
                Item("pręt Ø4 × 150 mm", m.get("wieza", "pret"), SECOND, arrow=False, anchor=rod),
                Item("2 osie Ø4 × 25 mm", m.get("wieza", "os1", "os-1"), SECOND, arrow=False),
                Item("2 sprężyny", m.get("wieza", "sprezyna1", "sprezyna-1"), (30, 125, 250), arrow=False),
            ],
            (-58, 22),
        )
    )
    whole = [k for k in m.parts if not k.startswith("podstawa_dol")]
    drives = [k for k in m.gear if k.startswith("servo") and "moc" not in k]
    out.append(
        Step(
            "r2_15_przewody",
            "Trasa przewodów",
            [
                Item("ramię", m.get("swiat", "podstawa_dol", *whole), GREY, arrow=False, anchor=(0, 0, 0)),
                Item("serwa", m.get("swiat", *drives), SERVO, arrow=False, anchor=(0, 0, 0)),
                Item(
                    "główna wiązka",
                    m.get("swiat", "wiazka"),
                    (40, 110, 240),
                    arrow=False,
                    anchor=(20, -52, 238),
                ),
                Item(
                    "odgałęzienia do serw",
                    m.get("swiat", "odgalezienie"),
                    (60, 170, 60),
                    arrow=False,
                    anchor=(30, -35, 282),
                ),
                Item(
                    "przewód chwytaka",
                    m.get("swiat", "chwytak_kabel"),
                    (190, 80, 170),
                    arrow=False,
                    anchor=(247, -45, 145),
                ),
                Item(
                    "zasilanie i USB",
                    m.get("swiat", "zasilanie"),
                    (150, 90, 40),
                    arrow=False,
                    anchor=(-150, 45, 10),
                ),
            ],
            (-68, 22),
        )
    )
    return out


def jaw_holes(name, sign, cfg):
    """Oparcia łbów śrub szczęki odczytane z pliku STL, w układzie chwytaka."""
    shift = (opening(cfg, cfg.rest_angles[5]) - 5) / 2
    points = mesh(name).reshape(-1, 3) @ rotation(0, sign * 90).T + [MOUNT_MM, sign * (shift + 10.5), 0]
    normal = np.cross(
        points.reshape(-1, 3, 3)[:, 1] - points.reshape(-1, 3, 3)[:, 0],
        points.reshape(-1, 3, 3)[:, 2] - points.reshape(-1, 3, 3)[:, 0],
    )
    # Dno wpustu łba leży 4 mm (tylna) albo 5 mm (przednia) pod wierzchem szczęki.
    flat = np.abs(normal[:, 2]) > 0.999 * np.linalg.norm(normal, axis=1)
    top = points[:, 2].max()
    rows = points.reshape(-1, 3, 3)[flat]
    rows = rows[np.abs(rows[:, 0, 2] - (top - (4 if sign > 0 else 5))) < 0.1].reshape(-1, 3)
    centers = []
    for p in rows:
        for c in centers:
            if np.hypot(*(p[:2] - np.mean(c, 0)[:2])) < 7:
                c.append(p)
                break
        else:
            centers.append([p])
    return [(np.min(c, 0) + np.max(c, 0)) / 2 for c in centers if len(c) > 20]


def finger_pivots(angle):
    """Osie obrotu palca biernego i obu stopek w układzie chwytaka, od spodu."""
    a = math.radians(angle)
    out = [[SEAT_MM + 44.1, 20, -24.4]]
    for sign in (-1, 1):
        out.append([SEAT_MM + 44.1 + 47 * math.cos(a), sign * (20 + 47 * math.sin(a)), -28.0])
    return out


def moved(item):
    return [np.asarray(m) + item.away for m in item.meshes]


def draw(step):
    """Obraz BGR z podpisami. Podpisy rysuje Qt, bo OpenCV nie ma polskich znaków."""
    axes = view(*step.camera)
    every = np.concatenate([np.reshape(m, (-1, 3)) for i in step.items for m in moved(i)])
    area = (270, 60, SIZE[0] - 540, SIZE[1] - 120)
    scale, origin = fit(every, axes, area)
    meshes = [(m, i.color) for i in step.items for m in moved(i)]
    image = shaded(meshes, axes, scale, origin, SIZE)
    return annotate(image, step, axes, scale, origin)


def annotate(image, step, axes, scale, origin):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPolygonF

    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    canvas = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888).copy()
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont("DejaVu Sans")
    font.setPixelSize(21)
    painter.setFont(font)
    metrics = QFontMetricsF(font)

    def spot(point):
        return QPointF(*place(point, axes, scale, origin))

    for item in step.items:
        away = np.asarray(item.away, float)
        if not item.arrow or not away.any():
            continue
        start, end = spot(item.middle + away), spot(item.middle)
        way = end - start
        length = math.hypot(way.x(), way.y())
        if length < 30:
            continue
        unit = way / length
        pen = QPen(QColor(*RED), 3, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(start + unit * 0.15 * length, end - unit * 14)
        side = QPointF(-unit.y(), unit.x())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*RED))
        painter.drawPolygon(QPolygonF([end, end - unit * 17 + side * 7, end - unit * 17 - side * 7]))
    # Podpisy w dwóch kolumnach, ułożone według wysokości, więc linie się nie krzyżują.
    sides = {-1: [], 1: []}
    for item in step.items:
        if item.anchor == (0, 0, 0):
            continue
        at = spot(item.middle + np.asarray(item.away, float))
        sides[-1 if at.x() < SIZE[0] / 2 else 1].append((at, item.label))
    for few, many in ((-1, 1), (1, -1)):
        while len(sides[many]) - len(sides[few]) > 1:
            pick = min(sides[many], key=lambda row: abs(row[0].x() - SIZE[0] / 2))
            sides[many].remove(pick)
            sides[few].append(pick)
    for side, rows in sides.items():
        rows.sort(key=lambda row: row[0].y())
        heights = [metrics.height() * (text.count("\n") + 1) + 14 for _, text in rows]
        tops = []
        low = 24.0
        for (at, _), h in zip(rows, heights):
            low = max(low, at.y() - h / 2)
            tops.append(low)
            low += h + 14
        spill = max(0.0, low - 14 - (SIZE[1] - 24))
        for i in reversed(range(len(tops))):
            limit = SIZE[1] - 24 - sum(heights[i:]) - 14 * (len(tops) - 1 - i)
            tops[i] = min(tops[i], limit) if spill else tops[i]
        for (at, text), y, h in zip(rows, tops, heights):
            w = max(metrics.horizontalAdvance(line) for line in text.split("\n")) + 20
            x = 16.0 if side < 0 else SIZE[0] - 16 - w
            painter.setPen(QPen(QColor(*INK), 1.6))
            painter.drawLine(QPointF(x + w if side < 0 else x, y + h / 2), at)
            painter.setBrush(QColor(*INK))
            painter.drawEllipse(at, 3.5, 3.5)
            painter.setBrush(QColor(255, 255, 255))
            box = QRectF(x, y, w, h)
            painter.drawRoundedRect(box, 5, 5)
            painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), text)
    painter.end()
    return crop(canvas)


def crop(canvas, margin=16):
    """Usuwa puste pasy nad i pod rysunkiem."""
    data = np.frombuffer(canvas.constBits(), np.uint8).reshape(canvas.height(), canvas.bytesPerLine())
    rows = np.flatnonzero((data[:, : 3 * canvas.width()] < 250).any(1))
    top = max(0, int(rows[0]) - margin)
    return canvas.copy(0, top, canvas.width(), min(canvas.height(), int(rows[-1]) + margin) - top)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rysunki montażu R2 z plików STL.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--tylko", help="początek nazwy jednego rysunku, np. r2_04")
    args = parser.parse_args(argv)
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([])
    args.folder.mkdir(parents=True, exist_ok=True)
    for step in steps(load_config()):
        if args.tylko and not step.name.startswith(args.tylko):
            continue
        path = args.folder / f"{step.name}.png"
        if not draw(step).save(str(path)):
            raise OSError(f"Nie zapisano {path}")
        print(path)
    del app


if __name__ == "__main__":
    main()

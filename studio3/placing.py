"""Otwarcie szczęk i wycofanie nad wieżą w PyBullet. Wymaga Pythona 3.11 i pakietu pybullet.

Szczęki to prostopadłościany o obrysie z CAD, poruszane kinematycznie. Klocki są sztywne.
"""

from dataclasses import dataclass, field
import math

import numpy as np

from host.config import BLOCK, BlockConfig
from host.simulation.stacking import Piece, nominal
from host.simulation.tower import OPEN, PICK_Z, RELEASE, slot
from host.stand import TOWER

from .physics import DARK, STEEL, box, world

DT = 1 / 1000
PAD = 0.010, 0.047, 0.060  # grubość, szerokość i wysokość szczęki [m], obrys STL
PAD_SHIFT = 0.0065  # szczęka sięga dalej z jednej strony klocka [m]
SETTLE_S = 0.3
REST_MM_S = 2.0
HIT_N = 0.02  # mniejszą siłę daje szum kontaktu
MOVED_MM, TILTED_DEG = 1.0, 1.0  # naruszenie wieży, założenie projektu


@dataclass(frozen=True)
class Release:
    """Warunki odłożenia. height_mm to dno klocka nad miejscem docelowym."""

    layers: int = 3  # ostatnia warstwa jest właśnie układana
    neighbours: int = 2  # klocki leżące już w tej warstwie
    size: BlockConfig = BLOCK
    height_mm: float = BLOCK.height_mm + RELEASE - PICK_Z  # tak odkłada obecny program
    dx_mm: float = 0.0  # wzdłuż klocka
    dy_mm: float = 0.0  # w stronę sąsiadów, przy ujemnej wartości od nich
    turn_deg: float = 0.0
    lag_s: float = 0.0  # opóźnienie jednej szczęki
    open_s: float = 0.7
    lift_mm_s: float = 25.0
    side_mm: float = 0.0  # przesunięcie boczne podczas wycofania
    friction: float = 0.4
    pieces: tuple = field(default=())

    def __post_init__(self):
        numbers = [v for v in vars(self).values() if type(v) in (int, float)]
        if not all(math.isfinite(v) for v in numbers):
            raise ValueError("Podaj skończone liczby.")
        if not 1 <= self.layers <= 12 or not 0 <= self.neighbours <= 2:
            raise ValueError("Wymagane 1–12 warstw i 0–2 sąsiadów.")
        if min(self.height_mm, self.open_s, self.lift_mm_s, self.friction) <= 0 or self.lag_s < 0:
            raise ValueError("Wysokość, czas otwarcia, prędkość i tarcie muszą być dodatnie.")
        if self.pieces and len(self.pieces) != 3 * (self.layers - 1) + self.neighbours + 1:
            raise ValueError("Podaj wszystkie klocki albo żadnego.")


def turn(yaw):
    return [0, 0, math.sin(math.radians(yaw) / 2), math.cos(math.radians(yaw) / 2)]


def tilt(b, body):
    up = b.getMatrixFromQuaternion(b.getBasePositionAndOrientation(body)[1])[8]
    return math.degrees(math.acos(max(-1.0, min(1.0, up))))


def place(r=Release(), record=None):
    """Puszcza klocek, otwiera szczęki i wycofuje je w górę. Zwraca ruch klocków i kontakty szczęk."""
    size = r.size
    count = 3 * (r.layers - 1) + r.neighbours + 1
    pieces = r.pieces or tuple(nominal(count, size))
    *below, moving = pieces
    target = slot(count - 1, size)
    with world() as b:
        b.setTimeStep(DT)
        b.setPhysicsEngineParameter(numSolverIterations=200)
        box(b, [0, 0, -0.01], [1, 1, 0.02], mu=r.friction, color=DARK)

        def block(piece: Piece, x, y, z, yaw):
            s = piece.size
            body = box(b, [0, 0, 0], [v / 1000 for v in s.size], s.mass_g / 1000, r.friction)
            b.resetBasePositionAndOrientation(body, [x / 1000, y / 1000, z / 1000 + s.height_mm / 2000], turn(yaw))
            return body

        placed, tops = [], [0.0] * (r.layers + 1)
        for i, piece in enumerate(below):
            at = slot(i, size)
            layer = i // 3
            placed.append(block(piece, at.x - TOWER[0], at.y - TOWER[1], tops[layer] + 0.02, at.yaw))
            tops[layer + 1] = max(tops[layer + 1], tops[layer] + piece.size.height_mm)
        for _ in range(int(SETTLE_S / DT)):
            b.stepSimulation()
        start = [b.getBasePositionAndOrientation(o)[0] for o in placed]

        yaw = target.yaw + r.turn_deg
        axis = np.array([math.cos(math.radians(target.yaw)), math.sin(math.radians(target.yaw))])
        side = np.array([-axis[1], axis[0]])
        goal = np.array([target.x - TOWER[0], target.y - TOWER[1]])
        # Dodatnie dy oznacza najechanie na sąsiada, który leży od strony środka wieży.
        inward = 1.0 if side @ goal <= 0 else -1.0
        xy = goal + r.dx_mm * axis + r.dy_mm * inward * side
        z = tops[r.layers - 1] + r.height_mm
        held = block(moving, *xy, z, yaw)
        ax = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))])
        across = np.array([-ax[1], ax[0]])
        pads = [box(b, [0, 0, 5 + i], PAD, 0, r.friction, STEEL) for i in range(2)]
        tip = z + PICK_Z  # końcówka nad dnem klocka
        reach = moving.size.length_mm / 2 + PAD[0] * 500
        hits, force, before = 0, 0.0, set(placed)
        opened = OPEN / 2
        steps_open = int((r.open_s + r.lag_s) / DT)
        rise = opened_height = 60.0
        steps_up = int(rise / r.lift_mm_s / DT)

        def move(i, gap, up, shift):
            sign = (1, -1)[i]
            c = xy + ax * sign * (reach + gap) + across * (PAD_SHIFT * 1000 + shift)
            pos = [c[0] / 1000, c[1] / 1000, (tip + up) / 1000 + PAD[2] / 2]
            old = np.array(b.getBasePositionAndOrientation(pads[i])[0])
            b.resetBasePositionAndOrientation(pads[i], pos, turn(yaw))
            speed = (np.array(pos) - old) / DT
            b.resetBaseVelocity(pads[i], speed.tolist() if np.linalg.norm(speed) < 1 else [0, 0, 0])

        def look():
            nonlocal hits, force
            touched = False
            for pad in pads:
                for c in b.getContactPoints(bodyA=pad):
                    if c[2] in before and c[9] > HIT_N:
                        touched, force = True, max(force, c[9])
            hits += touched

        for n in range(steps_open):
            t = n * DT
            for i in range(2):
                part = min(1.0, max(0.0, (t - (r.lag_s if i else 0)) / r.open_s))
                move(i, opened * part, 0, 0)
            b.stepSimulation()
            look()
            if record and n % 20 == 0:
                record(b, n)
        landed = b.getBasePositionAndOrientation(held)[0]
        released = hits
        before.add(held)  # po otwarciu szczęka nie powinna dotykać niczego
        hits = 0
        for n in range(steps_up):
            part = n / steps_up
            for i in range(2):
                move(i, opened, opened_height * part, r.side_mm * part)
            b.stepSimulation()
            look()
        for n in range(int(1 / DT)):
            b.stepSimulation()
            speed = max(math.hypot(*b.getBaseVelocity(o)[0]) for o in (*placed, held)) * 1000
            if n > 100 and speed < REST_MM_S:
                break
        end, rot = b.getBasePositionAndOrientation(held)
        drift = max((math.dist(p[:2], b.getBasePositionAndOrientation(o)[0][:2]) * 1000 for o, p in zip(placed, start)), default=0.0)
        lean = max((tilt(b, o) for o in (*placed, held)))
        seat = tops[r.layers - 1] + moving.size.height_mm / 2
        off = np.array(end[:2]) * 1000 - goal
        yaw_end = math.degrees(b.getEulerFromQuaternion(rot)[2])
        level = end[2] * 1000 - seat
        return dict(
            blad_mm=float(np.hypot(*off)),
            po_puszczeniu_mm=float(np.hypot(*(np.array(end[:2]) * 1000 - xy))),
            kat_deg=float((yaw_end - target.yaw + 90) % 180 - 90),
            nad_miejscem_mm=float(level),
            przechyl_deg=float(lean),
            ruch_wiezy_mm=float(drift),
            kontakt_otwarcia=released,
            kontakt_wycofania=hits,
            sila_N=float(force),
            predkosc_mm_s=float(speed),
            opadl=bool(landed[2] < z / 1000),
            dobrze=bool(abs(level) < 1 and lean < TILTED_DEG and drift < MOVED_MM and speed < REST_MM_S),
        )


def series(count, spread, size=BLOCK, seed=0, layers=2, **fixed):
    """Odłożenia z losowym błędem położenia, kąta i opóźnienia jednej szczęki. Zawsze z dwoma sąsiadami."""
    rng = np.random.default_rng(seed)
    for number in range(count):
        dx, dy = rng.normal(0, spread.xy_mm, 2)
        r = Release(
            layers=layers,
            size=size,
            dx_mm=float(dx),
            dy_mm=float(dy),
            turn_deg=float(rng.normal(0, spread.turn_deg)),
            lag_s=float(rng.uniform(0, 0.2)),
            **fixed,
        )
        yield dict(proba=number, dx_mm=r.dx_mm, dy_mm=r.dy_mm, obrot_deg=r.turn_deg, opoznienie_s=r.lag_s, **place(r))

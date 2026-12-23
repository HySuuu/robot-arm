"""Przesunięcie i kąt każdej warstwy wieży względem miejsca nominalnego.

Podstawa ma własne odniesienie: pomiar albo wpis po znaku @. Warstwy bez pomiaru leżą jak podstawa.
"""

from dataclasses import replace
from math import atan2, cos, degrees, dist, hypot, isfinite, radians, sin
from statistics import mean

import numpy as np

from host.config import BLOCK
from host.simulation.stability import margin
from host.simulation.tower import slot
from host.simulation.workbench import Obstacle
from host.stand import TOWER

from .codes import Code
from .evidence import reproject
from .faults import Fault
from .watch import angle_delta

LIMIT_MM = 8.0  # każdy klocek osobno
SPREAD_MM = 1.5  # od średniego przesunięcia warstwy
SPREAD_DEG = 1.0  # między wpisanym a zmierzonym kątem podstawy
ANGLE_DEG = 3.0
TURN_DEG = 0.5  # mniejszy kąt warstwy ginie w błędzie wykrywania, plan go pomija
EPS = 1e-6


class Misaligned(Fault):
    """Odrzucony pomiar. Zachowuje wynik każdego klocka, żeby wskazać przyczynę."""

    def __init__(self, blocks, code, **data):
        super().__init__(code, **data)
        self.blocks = blocks


def reference(text):
    fields, sep, values = text.partition("@")
    if not sep:
        return fields.strip(), None
    words = values.replace(",", ".").split()
    try:
        # Kąt wymaga znaku °, więc trzecia liczba bez niego pozostaje błędem.
        angle = float(words.pop()[:-1]) if len(words) == 3 and words[-1].endswith("°") else 0.0
        dx, dy = map(float, words)
    except ValueError:
        raise Fault(Code.BASE_FORMAT) from None
    if not isfinite(hypot(dx, dy)) or hypot(dx, dy) > LIMIT_MM:
        raise Fault(Code.BASE_RANGE)
    if not abs(angle) <= ANGLE_DEG:
        raise Fault(Code.BASE_TURN)
    return fields.strip(), (dx, dy, angle)


def anchor_text(offset, angle=0.0):
    """Zapis podstawy, który czyta reference. Kąt pojawia się tylko wtedy, gdy go zmierzono."""
    return " @ {:.3f} {:.3f}".format(*offset) + (f" {angle:.2f}°" if angle else "")


def of_layer(model, layer):
    """Przesunięcie i kąt warstwy. Warstwy ponad opisanymi leżą jak podstawa."""
    offsets, angles = model["offsets_mm"], model["angles_deg"]
    if layer < len(offsets):
        return offsets[layer], angles[layer]
    return model["base_mm"], model["base_deg"]


def turned(x, y, angle):
    """Obrót punktu wokół środka wieży."""
    c, s = cos(radians(angle)), sin(radians(angle))
    u, v = x - TOWER[0], y - TOWER[1]
    return TOWER[0] + u * c - v * s, TOWER[1] + u * s + v * c


def target(index, model=None, size=BLOCK):
    b = slot(index, size)
    if not model:
        return b
    (dx, dy), angle = of_layer(model, index // 3)
    x, y = turned(b.x, b.y, angle) if angle else (b.x, b.y)
    return replace(b, x=x + dx, y=y + dy, yaw=b.yaw + angle)


def rigid(nominal, measured):
    """Kąt i przesunięcie środka wieży z najmniejszych kwadratów (SVD, bez skali i odbicia).

    nominal, measured: tablice N × 2 odpowiadających sobie punktów. Zwraca kąt, przesunięcie i RMSE.
    """
    a, b = np.asarray(nominal, float), np.asarray(measured, float)
    ca, cb = a.mean(axis=0), b.mean(axis=0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    r = vt.T @ np.diag([1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    t = cb - r @ (ca - TOWER) - TOWER
    rest = (a - TOWER) @ r.T + TOWER + t - b
    return degrees(atan2(r[1, 0], r[0, 0])), t.tolist(), float(np.sqrt((rest**2).sum(axis=1).mean()))


def corners(x, y, yaw, size):
    c, s = cos(radians(yaw)), sin(radians(yaw))
    half = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]]) * [size.length_mm / 2, size.width_mm / 2]
    return half @ [[c, s], [-s, c]] + [x, y]


def signed(yaw, nominal):
    """Różnica kierunków prostokąta, od −90° do 90°."""
    return (yaw - nominal + 90) % 180 - 90


def turn(rows, size):
    """Wspólny obrót i przesunięcie klocków jednej warstwy. Kierunek ścian liczy się przez ich rogi."""
    nominal, measured = [], []
    for r in rows:
        b = slot(r["field"] - 1, size)
        nominal.append(corners(b.x, b.y, b.yaw, size))
        measured.append(corners(*r["measured_mm"], b.yaw + signed(r["yaw_deg"], b.yaw), size))
    return rigid(np.vstack(nominal), np.vstack(measured))


def nominal_frame(index, size=BLOCK):
    """Cztery cienkie listwy na płycie wokół nominalnego miejsca klocka."""
    b = slot(index, size)
    c, s = cos(radians(b.yaw)), sin(radians(b.yaw))
    bars = []
    side, end = b.width / 2 + 1, b.length / 2 + 1.5
    long, short = b.length + 6, b.width - 1
    for u, v, length, width in (
        (0, side, long, 3),
        (0, -side, long, 3),
        (end, 0, 3, short),
        (-end, 0, 3, short),
    ):
        bars.append(
            Obstacle("Prostopadłościan", b.x + u * c - v * s, b.y + u * s + v * c, 0, length, width, 3, b.yaw).mesh()
        )
    return np.concatenate(bars)


def deviations(tracks, initial, camera, size=BLOCK):
    """Pozycja nominalna, zmierzona i błąd każdego widocznego klocka."""
    items = dict(tracks)
    rows = []
    for row in initial:
        if row["visible_id"] is None:
            continue
        b = slot(row["field"] - 1, size)
        face = reproject(items[row["visible_id"]], camera, b.z + b.height)
        dx, dy = face.x - b.x, face.y - b.y
        rows.append(
            dict(
                field=row["field"],
                id=row["visible_id"],
                nominal_mm=[b.x, b.y],
                measured_mm=[face.x, face.y],
                yaw_deg=face.yaw,
                offset_mm=[dx, dy],
                shift_mm=hypot(dx, dy),
                angle_deg=angle_delta(face, b),
            )
        )
    center = [mean(axis) for axis in zip(*(r["offset_mm"] for r in rows))]
    for r in rows:
        r["spread_mm"] = dist(r["offset_mm"], center)
    return rows


def check(rows):
    """Limity obowiązują każdy klocek. Średnia nie może ukryć pojedynczego błędu."""
    for r in rows:
        if r["angle_deg"] > ANGLE_DEG:
            raise Misaligned(rows, Code.BASE_YAW, field=r["field"])
    far = [r for r in rows if r["shift_mm"] > LIMIT_MM + EPS]
    if far:
        raise Misaligned(rows, Code.BASE_SHIFT, rows=[(r["field"], r["shift_mm"]) for r in far])
    if any(r["spread_mm"] > SPREAD_MM + EPS for r in rows):
        raise Misaligned(rows, Code.BASE_SPREAD)


def estimate(tracks, initial, camera, base=None, size=BLOCK):
    layer = (max(row["field"] for row in initial) - 1) // 3
    rows = deviations(tracks, initial, camera, size)
    check(rows)
    vectors = [r["offset_mm"] for r in rows]
    shift = [mean(axis) for axis in zip(*vectors)] if vectors else None
    angle, fit_mm = 0.0, None
    if rows:
        found, moved, fit_mm = turn(rows, size)
        if abs(found) >= TURN_DEG:
            angle, shift = found, moved
    source = "założenie" if base is None else "wpis ręczny, bez pomiaru"
    if not layer and shift:
        if base is not None and (dist(base[:2], shift) > SPREAD_MM or abs(base[2] - angle) > SPREAD_DEG):
            raise Fault(Code.BASE_MISMATCH)
        base = (*shift, angle)
        source = "pomiar"
    *anchor, base_deg = base if base is not None else (0.0, 0.0, 0.0)
    drift = axis = None
    if layer and shift:
        if base is None:
            raise Fault(Code.BASE_REQUIRED)
        drift = dist(anchor, shift)
        axis = degrees(atan2(drift, size.height_mm * layer))
        if drift > 3:
            raise Fault(Code.BASE_DRIFT, drift=drift, angle=axis)
    count = max(3, layer + 1)
    offsets, angles = [anchor] * count, [base_deg] * count
    if shift:
        offsets[layer], angles[layer] = shift, angle
    model = dict(
        offsets_mm=offsets,
        angles_deg=angles,
        base_mm=anchor,
        base_deg=base_deg,
        fit_mm=fit_mm,
        visible=len(vectors),
        layer=layer + 1,
        reference_known=base is not None,
        reference_source=source,
        residual_mm=max((r["spread_mm"] for r in rows), default=None),
        mean_mm=mean(r["shift_mm"] for r in rows) if rows else None,
        max_mm=max((r["shift_mm"] for r in rows), default=None),
        blocks=rows,
        drift_mm=drift,
        axis_deg=axis,
    )
    reserve = margin([target(r["field"] - 1, model, size) for r in initial])
    if not isfinite(reserve) or reserve < 2:
        raise Fault(Code.BASE_MARGIN)
    model["margin_mm"] = reserve
    model["risk"] = (
        "uwaga"
        if reserve < 5 or (drift or 0) > 1.5
        else "brak pomiaru osi"
        if axis is None
        else "w granicach modelu"
    )
    return model


def describe(model):
    (dx, dy), turn_deg = of_layer(model, model["layer"] - 1)
    angle = model["axis_deg"]
    axis = "brak danych" if angle is None else f"{angle:.1f}°"
    source = "pomiar" if model["visible"] else "założenie"
    return (
        f"Warstwa {model['layer']} ({source}) • ΔX {dx:+.1f} mm • ΔY {dy:+.1f} mm"
        + (f" • obrót {turn_deg:+.1f}°" if turn_deg else "")
        + "\n"
        f"Oś: {axis} • zapas {model['margin_mm']:.1f} mm • {model['risk']}\n"
        f"Podstawa: {model['reference_source']}"
        + (
            f" • klocki średnio {model['mean_mm']:.1f} mm, najwięcej {model['max_mm']:.1f} mm"
            if model["visible"]
            else ""
        )
    )


def consistent(before, after):
    return (
        before["risk"] == after["risk"]
        and all(dist(a, b) <= 1 for a, b in zip(before["offsets_mm"], after["offsets_mm"]))
        and all(abs(a - b) <= SPREAD_DEG for a, b in zip(before["angles_deg"], after["angles_deg"]))
    )

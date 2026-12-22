"""Estimate a translation per visible layer, with an independent base reference."""

from dataclasses import replace
from math import atan2, degrees, dist, hypot, isfinite
from statistics import mean

from host.simulation.stability import margin
from host.simulation.tower import slot

from .evidence import reproject
from .watch import angle_delta


def reference(text):
    fields, sep, values = text.partition("@")
    if not sep:
        return fields.strip(), None
    try:
        dx, dy = map(float, values.replace(",", ".").split())
    except ValueError:
        raise ValueError("Po @ wpisz dwie liczby w mm, np. @ 2 -1.") from None
    if not isfinite(hypot(dx, dy)) or hypot(dx, dy) > 8:
        raise ValueError("Przesunięcie podstawy poza zakresem 8 mm.")
    return fields.strip(), (dx, dy)


def target(index, model=None):
    b = slot(index)
    if not model:
        return b
    dx, dy = model["offsets_mm"][index // 3]
    return replace(b, x=b.x + dx, y=b.y + dy)


def estimate(tracks, initial, camera, base=None):
    items = dict(tracks)
    layer = (max(row["field"] for row in initial) - 1) // 3
    vectors = []
    for row in initial:
        if row["visible_id"] is None:
            continue
        b = slot(row["field"] - 1)
        face = reproject(items[row["visible_id"]], camera, b.z + 15)
        if angle_delta(face, b) > 3:
            raise ValueError("Obrót ponad 3° • popraw ustawienie klocka.")
        vectors.append((face.x - b.x, face.y - b.y))
    shift = [mean(axis) for axis in zip(*vectors)] if vectors else None
    residual = max((dist(v, shift) for v in vectors), default=None)
    if residual is not None and residual > 1.5:
        raise ValueError("Niespójne przesunięcia klocków • sprawdź warstwę.")
    if shift and hypot(*shift) > 8:
        raise ValueError("Przesunięcie ponad 8 mm • sprawdź wieżę.")
    if not layer and shift:
        if base is not None and dist(base, shift) > 1.5:
            raise ValueError("Podstawa niezgodna z pomiarem.")
        base = shift
    anchor = list(base) if base is not None else [0.0, 0.0]
    drift = angle = None
    if layer and shift:
        if base is None:
            raise ValueError("Podaj pomiar podstawy po @, np. @ 0 0 dla wycentrowanej podstawy.")
        drift = dist(anchor, shift)
        angle = degrees(atan2(drift, 15 * layer))
        if drift > 3:
            raise ValueError(f"Odchylenie osi {drift:.1f} mm ({angle:.1f}°) • wstrzymano plan.")
    offsets = [anchor] * 3
    if shift:
        offsets[layer] = shift
    model = dict(
        offsets_mm=offsets,
        visible=len(vectors),
        layer=layer + 1,
        reference_known=base is not None,
        residual_mm=residual,
        drift_mm=drift,
        axis_deg=angle,
    )
    reserve = margin([target(r["field"] - 1, model) for r in initial])
    if not isfinite(reserve) or reserve < 2:
        raise ValueError("Zapas podparcia poniżej 2 mm • wstrzymano plan.")
    model["margin_mm"] = reserve
    model["risk"] = (
        "uwaga"
        if reserve < 5 or (drift or 0) > 1.5
        else "brak pomiaru osi"
        if angle is None
        else "w granicach modelu"
    )
    return model


def describe(model):
    dx, dy = model["offsets_mm"][model["layer"] - 1]
    angle = model["axis_deg"]
    axis = "brak danych" if angle is None else f"{angle:.1f}°"
    source = "pomiar" if model["visible"] else "założenie"
    return (
        f"Warstwa {model['layer']} ({source}) • ΔX {dx:+.1f} mm • ΔY {dy:+.1f} mm\n"
        f"Oś: {axis} • zapas {model['margin_mm']:.1f} mm • {model['risk']}"
    )


def consistent(before, after):
    return before["risk"] == after["risk"] and all(
        dist(a, b) <= 1 for a, b in zip(before["offsets_mm"], after["offsets_mm"])
    )

"""Reconcile visible faces with a proposed nominal tower before offline planning."""

from host.simulation.assembly import overlap
from host.simulation.tower import slot

from .alignment import estimate, reference
from .evidence import reproject
from .watch import angle_delta, distance


def reconcile(tracks, declaration, camera=None):
    return inspect_tower(tracks, declaration, camera)[:2]


def inspect_tower(tracks, declaration, camera=None, *, measure=False):
    declaration, base = reference(declaration)
    if len(dict(tracks)) != len(tracks):
        raise ValueError("Powtórzone ID w obrazie.")
    automatic = declaration.strip().lower() == "auto"
    try:
        labels = [] if automatic else [int(v) for v in declaration.replace(",", " ").split()]
    except ValueError:
        raise ValueError("Podaj auto lub numery pól 1–9.") from None
    if not automatic and (
        not labels or len(set(labels)) != len(labels) or not set(labels) <= set(range(1, 10))
    ):
        raise ValueError("Wpisz różne pola 1–9.")
    fixed = {n - 1 for n in labels}
    layer = max(fixed, default=0) // 3
    if not set(range(layer * 3)) <= fixed:
        raise ValueError("Uzupełnij wszystkie niższe warstwy.")
    if layer and (camera is None or camera[2] <= 15 * (layer + 1)):
        raise ValueError("Ustaw pozycję kamery nad wieżą.")
    seen = {}
    loose = []
    for key, obj in tracks:
        if obj.kind != "Klocek Jenga" or obj.z != 0:
            raise ValueError("Wymagany obraz Jengi.")
        face = reproject(obj, camera, 15 * (layer + 1))
        matches = [
            i
            for i in range(3 * layer, 3 * layer + 3)
            if distance(face, slot(i)) <= 10 and angle_delta(face, slot(i)) <= 5
        ]
        if matches:
            i = matches[0]
            if i in seen or (not automatic and i not in fixed):
                raise ValueError(f"Konflikt obserwacji pola {i + 1}.")
            fixed.add(i)
            seen[i] = key
        elif any(overlap(item.box, slot(j).obstacle().box) for item in (obj, face) for j in range(3)):
            raise ValueError(f"ID {key} przy wieży • sprawdź pozycję i obrót.")
        else:
            loose.append((key, obj))
    if not fixed:
        raise ValueError("Brak rozpoznanych pól podstawy.")
    if len(fixed) == 9:
        raise ValueError("Wieża jest kompletna.")
    if (not loose and not measure) or len(loose) + len(fixed) > 9:
        raise ValueError("Sprawdź liczbę luźnych klocków. Limit łącznie wynosi 9.")
    initial = [dict(field=i + 1, visible_id=seen.get(i)) for i in sorted(fixed)]
    return loose, initial, estimate(tracks, initial, camera, base)

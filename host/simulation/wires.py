"""Przestrzeń przewodów dla planera: łańcuch kapsuł wzdłuż krzywej, wymiary w mm."""

import numpy as np

from host.simulation.hardware_view import centerline, wire_routes

# Zapas wokół przewodu na ugięcie i inne ułożenie niż w modelu. Założenie do przymiarki.
SLACK = 5.0
# Zasilanie leży na płycie za podstawą i nie porusza się z ramieniem.
FIXED = "zasilanie"


def capsules(frames, finger_deg=None):
    """Końce odcinków, promienie i nazwy przewodów poruszających się z ramieniem."""
    starts, ends, radii, names = [], [], [], []
    for name, (points, radius, _) in wire_routes(frames, finger_deg).items():
        if name.startswith(FIXED):
            continue
        line = centerline(points)
        starts.append(line[:-1])
        ends.append(line[1:])
        radii += [radius] * (len(line) - 1)
        names += [name] * (len(line) - 1)
    return np.concatenate(starts), np.concatenate(ends), np.array(radii), names


def segment_box(starts, ends, box):
    """Odległość odcinków od pełnego prostopadłościanu. 0 oznacza przecięcie."""
    center, axes, half = box
    p, q = (starts - center) @ axes, (ends - center) @ axes
    step = q - p

    def outside(t):
        point = p + t[:, None] * step
        return point - np.clip(point, -np.asarray(half), half)

    # Kwadrat odległości jest wypukły wzdłuż odcinka, więc szukamy zmiany znaku pochodnej.
    low, high = np.zeros(len(p)), np.ones(len(p))
    for _ in range(30):
        middle = (low + high) / 2
        rising = np.einsum("ij,ij->i", outside(middle), step) > 0
        high = np.where(rising, middle, high)
        low = np.where(rising, low, middle)
    return np.minimum.reduce([np.linalg.norm(outside(t), axis=1) for t in (low, high)])


def wire_gap(space, box, limit):
    """Odstęp pudełka od przewodów z capsules(), nie większy niż limit."""
    starts, ends, radii, _ = space
    center, axes, half = box
    span = np.abs(axes) @ half
    apart = np.maximum(np.minimum(starts, ends) - center - span, center - span - np.maximum(starts, ends))
    near = np.linalg.norm(np.maximum(0, apart), axis=1) - radii < limit
    if not near.any():
        return limit
    return min(limit, float((segment_box(starts[near], ends[near], box) - radii[near]).min()))


def wire_hits(space, boxes, slack=0.0):
    """Pary (przewód, numer pudełka od 1), dla których pudełko wchodzi w przestrzeń przewodu."""
    if not boxes:
        return []
    starts, ends, radii, names = space
    low = np.minimum(starts, ends) - radii[:, None] - slack
    high = np.maximum(starts, ends) + radii[:, None] + slack
    hits = []
    for index, box in enumerate(boxes, 1):
        center, axes, half = box
        span = np.abs(axes) @ half
        near = np.flatnonzero(((low < center + span) & (high > center - span)).all(axis=1))
        if not len(near):
            continue
        close = near[segment_box(starts[near], ends[near], box) < radii[near] + slack]
        hits += [(name, index) for name in dict.fromkeys(names[i] for i in close)]
    return hits

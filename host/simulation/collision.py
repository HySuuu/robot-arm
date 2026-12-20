"""Przecięcia powierzchni STL z prostopadłościanem i próbkowanie planu."""

import math

import numpy as np


def mesh_hits_box(triangles, box, inset=0.01):
    """SAT w układzie pudełka. Trzy osie pudełka, normalna i dziewięć iloczynów wektorowych."""
    center, frame, half = box
    radius = np.asarray(half) - inset
    local = (triangles - center) @ frame
    keep = ((local.min(axis=1) < radius) & (local.max(axis=1) > -radius)).all(axis=1)
    tri = local[keep]
    if not len(tri):
        return False
    edges = np.roll(tri, -1, axis=1) - tri
    normals = np.cross(edges[:, 0], edges[:, 1])
    cross = np.cross(edges[:, :, None], np.eye(3)).reshape(len(tri), 9, 3)
    axes = np.concatenate((normals[:, None], cross), axis=1)
    projections = axes @ tri.transpose(0, 2, 1)
    extents = np.abs(axes) @ radius
    separated = (projections.min(axis=2) > extents) | (projections.max(axis=2) < -extents)
    return bool((~separated.any(axis=1)).any())


def box_contacts(parts, box, name="przeszkoda", pads=False):
    pairs = []
    center, frame, half = box
    extent = np.abs(frame) @ half
    for key, (origin, axes, lengths) in parts.bounds.items():
        if np.any(np.abs(center - origin) > extent + np.abs(axes) @ lengths):
            continue
        # Nominalna szczelina nie obejmuje występów okładzin po 2 mm.
        margin = [0.01, 2.05, 0.01] if pads and key.startswith("szczeka") else 0.01
        if mesh_hits_box(parts[key], box, margin):
            pairs.append((key, name))
    return pairs


def checkpoints(rows, degrees=3):
    """Każdy węzeł i podział odcinków do maksymalnie 3° zmiany na oś."""
    yield 0.0, rows[0][1:]
    elapsed = 0.0
    for a, b in zip(rows, rows[1:]):
        distance = max(abs(x - y) for x, y in zip(a[1:], b[1:]))
        steps = max(1, math.ceil(1.5 * distance / degrees))
        for i in range(1, steps + 1):
            t = i / steps
            u = t * t * (3 - 2 * t)
            yield elapsed + t * b[0], [x + u * (y - x) for x, y in zip(a[1:], b[1:])]
        elapsed += b[0]

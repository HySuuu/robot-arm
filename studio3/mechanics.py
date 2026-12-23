"""Tooling and cable checks against the same geometry as the viewport."""

import numpy as np

from host.simulation.assembly import spring_meshes
from host.simulation.collision import mesh_hits_box
from host.simulation.hardware_view import hardware


def wire_metrics(points):
    """Length and smallest circumradius of three successive centreline samples."""
    delta = np.diff(points, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    twice_area = np.linalg.norm(np.cross(delta[:-1], delta[1:]), axis=1)
    chord = np.linalg.norm(points[2:] - points[:-2], axis=1)
    radius = np.divide(
        lengths[:-1] * lengths[1:] * chord,
        2 * twice_area,
        out=np.full_like(twice_area, np.inf),
        where=twice_area > 1e-8,
    )
    return float(lengths.sum()), float(radius.min(initial=np.inf))


def inspect_pose(parts, boxes, paths=None, wires=True):
    extras = hardware(parts.frames, wires, paths=paths)
    hits = []
    if not boxes:
        return hits
    # Sprężyny z prętem mieszczą się w kuli wokół barku: hypot(125, 75) mm i promień pręta.
    shoulder = parts.frames[1][0][0]
    if any(np.linalg.norm(np.maximum(0, np.abs(axes.T @ (shoulder - c)) - h)) < 150 for c, axes, h in boxes):
        extras.update(spring_meshes(parts.frames))
    # One vectorized broad phase for all hardware meshes.
    # The table supports the objects. Their margin may extend below z=0.
    names = [name for name in extras if not name.startswith(("platforma", "profil_", "M4_"))]
    meshes = [extras[k][0] for k in names]
    vertices = np.concatenate(meshes).reshape(-1, 3)
    starts = np.cumsum([0] + [m.size // 3 for m in meshes[:-1]])
    low = np.minimum.reduceat(vertices, starts, axis=0)
    high = np.maximum.reduceat(vertices, starts, axis=0)
    for index, box in enumerate(boxes, 1):
        center, axes, half = box
        span = np.abs(axes) @ half
        near = ((low < center + span) & (high > center - span)).all(axis=1)
        for i in np.flatnonzero(near):
            if mesh_hits_box(meshes[i], box):
                hits.append((names[i], index))
    return hits


def audit_scene(cfg, q, objects):
    from host.simulation.assembly import assembly

    paths = {}
    rest = {}
    inspect_pose(assembly(cfg.rest_angles, cfg)[0], [], rest)
    hits = inspect_pose(assembly(q, cfg)[0], [o.box for o in objects], paths)
    lines = ["Bieżąca pozycja • wymiary w mm"]
    for key, title in (("wiazka1", "Wiązka główna"), ("chwytak_kabel", "Chwytak")):
        length, radius = wire_metrics(paths[key])
        delta = length - wire_metrics(rest[key])[0]
        lines.append(f"{title}   {length:.1f}   Δ {delta:+.1f}   min. R {radius:.1f}")
    lines.append("Δ względem pozycji spoczynkowej. Promień z próbek osi przewodu.")
    lines.append(f"Przecięcia osprzętu z obiektami sceny • {len(hits)}")
    lines.extend(f"{key} / obiekt {i}" for key, i in hits[:12])
    return "\n".join(lines)

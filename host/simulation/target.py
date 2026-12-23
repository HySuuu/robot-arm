"""Planowanie TCP w symulatorze. Współrzędne w mm."""

import math

import numpy as np

from host.ik import solve_tcp
from host.ik.analysis import explain
from host.simulation.assembly import assembly, risks
from host.simulation.collision import checkpoints
from host.simulation.scene import geometry
from host.simulation.show import plan


def pick_xy(u, v, height, azimuth, elevation, zoom, equipment):
    if not 0 <= u < 860 or not 48 <= v < 575:
        raise ValueError("Kliknij w obszarze modelu.")
    a, e = np.radians([azimuth, elevation])
    if abs(np.sin(e)) < 0.25:
        raise ValueError("Zwiększ elewację lub wybierz widok z góry.")
    scale = 0.65 * zoom
    x = (u - 430) / scale
    y = ((v - 327) / scale + (height - (130 if equipment else 155)) * np.cos(e)) / np.sin(e)
    return float(x * np.cos(a) + y * np.sin(a)), float(x * np.sin(a) - y * np.cos(a))


def target_plan(cfg, start, xyz, pitch):
    x, y, z = xyz
    if not all(map(math.isfinite, (*xyz, pitch))) or x < 0 or z < 0 or not -90 <= pitch <= 90:
        raise ValueError("Wymagane X i Z ≥ 0 oraz pochylenie od −90 do 90°.")
    base, ik = solve_tcp(xyz, pitch_deg=pitch, roll_deg=start[4], cfg=cfg)
    if not ik.reachable or not ik.within_limits:
        raise explain(xyz, pitch=pitch, roll=start[4], cfg=cfg) or ValueError("Cel poza limitami serw.")
    end = [
        base,
        ik.servo_shoulder_deg,
        ik.servo_elbow_deg,
        ik.servo_wrist_deg,
        *start[4:],
    ]
    if np.linalg.norm(geometry(end, cfg)[0][-1] - xyz) > 0.05:
        raise ValueError("Pozycja po przeliczeniu IK odbiega od celu.")
    return plan([[1, *start], [1.5, *end]], cfg)


def trace_plan(rows, cfg, objects):
    for t, angles in checkpoints(rows):
        parts, tip, _ = assembly(angles, cfg)
        yield t, tip, risks(parts, objects)


def route_plan(cfg, start, points):
    """Każdy punkt zawiera X, Y, Z i pochylenie. Czas w wierszu dotyczy jednego odcinka."""
    if not 1 <= len(points) <= 199:
        raise ValueError("Trasa wymaga od 1 do 199 celów.")
    rows = [[1, *start]]
    for i, point in enumerate(points, 1):
        try:
            x, y, z, pitch = point
            segment = target_plan(cfg, rows[-1][1:], [x, y, z], pitch)
        except ValueError as exc:
            raise ValueError(f"Punkt {i} • {exc}") from exc
        rows.append(segment[-1])
    return rows

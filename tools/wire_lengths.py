"""Długość przewodu każdego serwa od otworu w pokrywie, w całym zakresie osi.

python -m tools.wire_lengths
"""

import itertools

import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly
from host.simulation.hardware_view import centerline, wire_routes

BRANCHES = (0, 3, 6, 9, 11)  # punkty wiązki, z których wychodzą odgałęzienia
BOX_MM = 150  # od otworu w pokrywie do złącza Motorino, z pętlą serwisową
STEPS = 6


def span(points):
    return float(np.linalg.norm(np.diff(centerline(points), axis=0), axis=1).sum())


def lengths(angles, cfg):
    parts, _, _ = assembly(angles, cfg)
    routes = {name: points for name, (points, _, _) in wire_routes(parts.frames).items()}
    main = centerline(routes["wiazka1"])
    along = np.r_[0, np.linalg.norm(np.diff(main, axis=0), axis=1).cumsum()]
    found = [along[4 * k] + span(routes[f"odgalezienie{i}"]) for i, k in enumerate(BRANCHES)]
    return found + [along[4 * BRANCHES[-1]] + span(routes["chwytak_kabel"])]


def limits(cfg, steps=STEPS):
    """Najkrótsza i najdłuższa trasa każdego kanału w mm. Obrót podstawy nie zmienia tras w modelu."""
    grid = [np.linspace(*cfg.joint_limits[i], steps) for i in (1, 2, 3, 4)]
    rows = np.array([lengths([90, *pose, 90], cfg) for pose in itertools.product(*grid)])
    return rows.min(0), rows.max(0)


def main():
    low, high = limits(load_config())
    print("Kanał  najkrócej  najdłużej  przewód od Motorino")
    for i, (a, b) in enumerate(zip(low, high)):
        print(f"{i:5}  {a:6.0f} mm  {b:6.0f} mm  {np.ceil((b + BOX_MM) / 10) * 10:6.0f} mm")
    print(f"Doliczono {BOX_MM} mm w skrzynce. Od wyniku odejmij zmierzoną długość przewodu serwa.")


if __name__ == "__main__":
    main()

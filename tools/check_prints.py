"""Wydruki: wymiary, szczelność siatki, miejsce na stole i powierzchnie do podparcia. STL tylko do odczytu.

python -m tools.check_prints --stol 256 256
"""

import argparse
from collections import Counter

import numpy as np

from host.simulation.assembly import STL, mesh

BRIM_MM = 5.0  # wolny margines z każdej strony


def closed(triangles):
    """Każda krawędź szczelnej siatki należy do dwóch trójkątów o przeciwnych kierunkach."""
    points = [tuple(p) for p in np.round(triangles.reshape(-1, 3), 4).tolist()]
    edges = Counter()
    for i in range(0, len(points), 3):
        a, b, c = points[i : i + 3]
        edges.update([(a, b), (b, c), (c, a)])
    return all(edges[b, a] == n for (a, b), n in edges.items() if a != b)


def fits(triangles, bed):
    """Najmniejszy obrót w stopniach, przy którym część z marginesem mieści się na stole, albo None."""
    flat = np.unique(np.round(triangles.reshape(-1, 3)[:, :2], 2), axis=0)
    room = np.asarray(bed, float) - 2 * BRIM_MM
    for angle in range(91):
        a = np.radians(angle)
        turned = flat @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        if (np.ptp(turned, axis=0) <= room).all():
            return angle
    return None


def overhang(triangles):
    """Pole poziomych powierzchni zwróconych w dół, które nie leżą na stole, w mm²."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    size = np.linalg.norm(normal, axis=1)
    low = triangles[:, :, 2].mean(1) > triangles[:, :, 2].min() + 0.05
    return float(size[(normal[:, 2] < -0.99 * size) & low].sum() / 2)


def report(bed):
    for path in sorted(STL.glob("*.stl")):
        triangles = mesh(path.stem).astype(float)
        yield (
            path.stem,
            np.ptp(triangles.reshape(-1, 3), axis=0),
            closed(triangles),
            fits(triangles, bed),
            overhang(triangles),
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Kontrola plików STL przed drukiem.")
    parser.add_argument("--stol", type=float, nargs=2, default=(256, 256), metavar=("X", "Y"))
    args = parser.parse_args(argv)
    bad = 0
    for name, size, solid, angle, area in report(args.stol):
        notes = [] if solid else ["siatka nieszczelna"]
        if angle is None:
            notes.append("nie mieści się na stole")
        elif angle:
            notes.append(f"obróć na stole o {angle}°")
        if area > 40:
            notes.append(f"mostki lub zwisy {area:.0f} mm²")
        bad += not solid or angle is None
        print(f"{name:20} {size[0]:6.1f} × {size[1]:5.1f} × {size[2]:4.1f} mm  {', '.join(notes)}")
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())

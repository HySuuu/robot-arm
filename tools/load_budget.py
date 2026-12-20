"""Obciążenie statyczne w poziomie. Dane domyślne to scenariusz, nie pomiar."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly


def solid(triangles):
    a, b, c = np.asarray(triangles, dtype=float).transpose(1, 0, 2)
    weights = np.einsum("ij,ij->i", a, np.cross(b, c))
    return abs(weights.sum()) / 6000, np.average((a + b + c)[:, 0] / 4, weights=weights)


def budget(fraction=0.65, masses=None, density=1.27):
    # Poziomy układ odniesienia do statyki, poza zakresem komend barku.
    cfg = load_config()
    parts = assembly([90, 0, 0, 90, 90, 90], cfg)[0]
    rows = {}
    for key, triangles in parts.items():
        if key.startswith("podstawa") or key == "obrotnica":
            continue
        volume, x = solid(triangles)
        full = key.startswith(("czop", "listwa", "zebatka"))
        group = 0 if key in ("ramie", "czop0") else 1 if key in ("przedramie", "czop1") else 2
        rows[key] = (float(volume * density * (1 if full else fraction)), float(x), group)
    rows.update(
        servo2=(60, 140, 0),
        servo3=(55, 260, 1),
        servo4=(14, 308, 2),
        servo5=(14, 352, 2),
        osprzet=(35, 320, 2),
        klocek=(18, 416, 2),
    )
    for key, value in (masses or {}).items():
        if key not in rows or type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Błędna masa lub nazwa: {key}")
        rows[key] = (value, *rows[key][1:])
    moments = [
        sum(m * (x - origin) for m, x, g in rows.values() if g >= i) / 10000
        for i, origin in enumerate((0, 140, 260))
    ]
    return rows, moments


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--masses", type=Path, help="JSON z masami w gramach")
    parser.add_argument("--currents", type=float, nargs=6, help="Prądy równoczesne kanałów 0–5 [A]")
    args = parser.parse_args()
    masses = json.loads(args.masses.read_text(encoding="utf-8")) if args.masses else {}
    if not isinstance(masses, dict):
        parser.error("Podaj obiekt JSON")
    for f in (0.50, 0.65, 0.80):
        rows, moments = budget(f, masses)
        print(
            f"{f:.0%} objętości dla części niepełnych, masa z klockiem {sum(v[0] for v in rows.values()):.1f} g"
        )
        for name, m in zip(("bark", "łokieć", "nadgarstek"), moments):
            print(f"  {name}: {m:.2f} kgf·cm, {m * 0.0980665:.2f} N·m")
        if f == 0.65:
            print(json.dumps({k: round(v[0], 2) for k, v in rows.items()}))
    if args.currents:
        if not all(math.isfinite(v) and v >= 0 for v in args.currents):
            parser.error("Podaj nieujemne prądy")
        print(f"Suma {sum(args.currents):.2f} A, różnica do 4 A: {4 - sum(args.currents):+.2f} A")
    else:
        print("Brak pomiaru prądów. 5 V × 4 A = 20 W nominalnie.")

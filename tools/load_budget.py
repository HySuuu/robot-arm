"""Obciążenie statyczne w poziomie. Dane domyślne to scenariusz, nie pomiar."""

import argparse
import json
import math
from pathlib import Path

from host.simulation.loads import budget, shoulder_load, solid, springs

__all__ = ["budget", "shoulder_load", "solid", "springs"]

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

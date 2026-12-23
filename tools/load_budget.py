"""Obciążenie statyczne w poziomie. Dane domyślne to scenariusz, nie pomiar."""

import argparse
import json
import math
from pathlib import Path

from host.config import load_config
from host.simulation.loads import budget, shoulder_load, solid, springs

__all__ = ["budget", "power_report", "shoulder_load", "solid", "springs"]


def power_report(power, currents=None):
    """Porównuje sumę prądów z najsłabszym elementem toru zasilania serw."""
    name, limit = power.weakest
    text = (
        f"{power.supply}: {power.voltage_v:g} V, {power.supply_a:g} A. "
        f"Tor serw ogranicza {name}: {limit:g} A ({power.voltage_v * limit:g} W)."
    )
    if currents is None:
        return text + "\nBrak pomiaru prądów."
    if len(currents) != 6 or not all(math.isfinite(v) and v >= 0 for v in currents):
        raise ValueError("Podaj sześć nieujemnych prądów")
    total = math.fsum(currents)
    verdict = "PRZEKROCZENIE" if total > limit else "w granicy katalogowej"
    return text + f"\nSuma {total:.2f} A, zapas {limit - total:+.2f} A • {verdict}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--masses", type=Path, help="JSON z masami w gramach")
    parser.add_argument("--currents", type=float, nargs=6, help="Prądy równoczesne kanałów 0–5 [A]")
    parser.add_argument("--config", type=Path, help="Inny plik YAML z sekcją power")
    args = parser.parse_args(argv)
    masses = json.loads(args.masses.read_text(encoding="utf-8")) if args.masses else {}
    if not isinstance(masses, dict):
        parser.error("Podaj obiekt JSON")
    try:
        power = power_report(load_config(args.config).power, args.currents)
    except ValueError as exc:
        parser.error(str(exc))
    for f in (None, 0.50, 0.65, 0.80):
        rows, moments = budget(f, masses)
        print(
            f"{'Ustawienia druku' if f is None else f'{f:.0%} objętości dla części niepełnych'}, masa z klockiem {sum(v[0] for v in rows.values()):.1f} g"
        )
        for name, m in zip(("bark", "łokieć", "nadgarstek"), moments):
            print(f"  {name}: {m:.2f} kgf·cm, {m * 0.0980665:.2f} N·m")
        if f is None:
            print(json.dumps({k: round(v[0], 2) for k, v in rows.items()}))
    print(power)


if __name__ == "__main__":
    main()

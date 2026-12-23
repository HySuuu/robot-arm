"""Opóźnienie, stała czasowa i martwa strefa serwa z zapisu próby. Nie łączy się z Uno.

python -m tools.servo_response proba.csv --json reakcja.json

Plik CSV ze średnikami ma kolumny t_s;zadane_deg;zmierzone_deg. Opis próby: docs/64_fizyka.md.
"""

import argparse
import csv
from dataclasses import asdict
import json
import math
from pathlib import Path

import numpy as np

from host.simulation.actuator import fit

FIELDS = ["t_s", "zadane_deg", "zmierzone_deg"]


def read(path):
    table = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [name.strip() for name in table.fieldnames or []][:3] != FIELDS:
        raise ValueError(f"Pierwszy wiersz musi zawierać {';'.join(FIELDS)}")
    rows = []
    for line, row in enumerate(table, 2):
        try:
            rows.append([float((row[name] or "").replace(",", ".")) for name in FIELDS])
        except ValueError as exc:
            raise ValueError(f"Wiersz {line}: podaj trzy liczby") from exc
    data = np.array(rows, float)
    if len(data) < 10 or not np.isfinite(data).all():
        raise ValueError("Potrzeba co najmniej 10 pełnych wierszy")
    return data.T


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--speed", type=float, default=math.inf, help="ograniczenie prędkości w próbie [°/s]")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    try:
        times, command, measured = read(args.csv)
        response, error = fit(times, command, measured, args.speed)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Opóźnienie {response.delay_s * 1000:.0f} ms")
    print(f"Stała czasowa {response.lag_s * 1000:.0f} ms")
    print(f"Martwa strefa {response.deadband_deg:.2f}°")
    print(f"Błąd dopasowania {error:.2f}° (średniokwadratowy, {len(times)} próbek)")
    if args.json:
        data = asdict(response) | {"rmse_deg": error, "probki": len(times)}
        data["speed_deg_s"] = args.speed if math.isfinite(args.speed) else None
        args.json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

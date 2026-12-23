"""Seria chwytów w PyBullet z losowanymi tolerancjami. Nie łączy się z Uno.

python -m tools.grasp_trials raport --count 200 --torque 1.8
python -m tools.grasp_trials raport --repeat 17

Wymaga Pythona 3.11 i pakietu pybullet. Każdy wiersz CSV ma komplet parametrów próby.
"""

import argparse
import csv
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np

from host.config import load_config
from tools.gripper_report import wilson
from tools.spring_report import write

DRAWN = {
    "mass_g": "Masa klocka",
    "width_mm": "Szerokość klocka",
    "offset_mm": "Przesunięcie klocka",
    "torque_ncm": "Moment na zębatce",
    "pad_friction": "Tarcie okładziny",
    "pad_stiffness": "Sztywność okładziny",
    "delay_ms": "Opóźnienie serwa",
    "lag_ms": "Stała czasowa serwa",
    "deadband_deg": "Martwa strefa serwa",
}


def load():
    try:
        import pybullet  # noqa: F401
    except ImportError as exc:
        raise ValueError("Brakuje pybullet. Zainstaluj requirements-physics.txt w Pythonie 3.11") from exc
    from studio3 import grasp

    return grasp


def report(folder, trial=None, spread=None, count=100, seed=0):
    g = load()
    trial, spread = trial or g.Trial(), spread or g.Spread()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows = list(g.series(load_config(), trial, spread, count, seed))
    # repr zachowuje pełną dokładność, więc próbę można powtórzyć z samego wiersza.
    write(
        folder / "proby.csv",
        list(rows[0]),
        [[repr(v) if isinstance(v, float) else v for v in r.values()] for r in rows],
    )
    good = sum(r["utrzymany"] for r in rows)
    low, high = wilson(good, count)
    lines = [
        "# Seria chwytów",
        "",
        f"{count} prób, ziarno {seed}. Wynik modelu, bez pomiaru chwytaka.",
        "",
        f"Utrzymane: {good} z {count}, {good / count:.0%} (95%: {low:.0%}–{high:.0%}).",
        "",
        "| Parametr | Najmniej | Najwięcej | Związek z zapasem tarcia |",
        "| --- | ---: | ---: | ---: |",
    ]
    margin = np.array([r["zapas_N"] for r in rows])
    for key, title in DRAWN.items():
        values = np.array([r[key] for r in rows], float)
        known = count > 2 and values.std() > 1e-12 and margin.std() > 1e-12
        link = f"{np.corrcoef(values, margin)[0, 1]:+.2f}" if known else "–"
        lines.append(f"| {title} | {values.min():.3g} | {values.max():.3g} | {link} |")
    phases = [r["poslizg_faza"] for r in rows if r["poslizg_faza"]]
    lines += [
        "",
        "Związek to współczynnik korelacji: +1 lub −1 oznacza silny wpływ, wartość bliska 0 słaby.",
        "",
    ]
    lines += [f"- Poślizg, {name}: {phases.count(name)}" for name in dict.fromkeys(phases)] or [
        "Poślizgu nie wykryto."
    ]
    lines += [
        "",
        "## Parametry środkowe",
        "",
        *[f"- `{k}`: {v}" for k, v in asdict(trial).items()],
        "",
        "## Rozrzut",
        "",
        *[f"- `{k}`: {v}" for k, v in asdict(spread).items()],
        "",
        "Zera w `pad_friction` i `pad_stiffness` oznaczają wartości z tabeli materiałów. "
        "Tarcie, sztywność i moment serwa są założeniami.",
        "",
        "Plik proby.csv: separator to średnik, znak dziesiętny to kropka.",
    ]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def repeat(folder, number):
    """Powtarza próbę z zapisanego wiersza. Zwraca wynik i informację, czy jest taki sam."""
    g = load()
    with (Path(folder) / "proby.csv").open(encoding="utf-8", newline="") as handle:
        row = next((r for r in csv.DictReader(handle, delimiter=";") if int(r["proba"]) == number), None)
    if row is None:
        raise ValueError(f"Brak próby {number}")
    trial = g.Trial(
        **{f.name: row[f.name] if f.type in (str, "str") else float(row[f.name]) for f in fields(g.Trial)}
    )
    result = g.grasp(load_config(), trial)
    return result, float(row["poslizg_mm"]) == result["poslizg_mm"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--torque", type=float, default=1.8, help="moment na zębatce [N·cm]")
    parser.add_argument("--acceleration", type=float, default=4.0, help="przyspieszenie [m/s²]")
    parser.add_argument("--pad", default="guma", help="materiał okładziny")
    parser.add_argument("--repeat", type=int, metavar="NUMER", help="powtórz jedną zapisaną próbę")
    args = parser.parse_args(argv)
    try:
        if args.repeat is not None:
            result, same = repeat(args.folder, args.repeat)
            print("\n".join(f"{k}: {v}" for k, v in result.items()))
            print("Wynik zgodny z zapisem" if same else "Wynik różni się od zapisu")
            return
        trial = load().Trial(torque_ncm=args.torque, acceleration=args.acceleration, pad=args.pad)
        report(args.folder, trial, count=args.count, seed=args.seed)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

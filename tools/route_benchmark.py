"""Skuteczność i czas planera na trudnych scenach. Nie łączy się z Uno.

python -m tools.route_benchmark raport
python -m tools.route_benchmark raport --seeds 10 --seconds 60 --scenes moje_sceny.json

Czas obliczeń zależy od komputera. Trasy dla tego samego ziarna są takie same, o ile mieszczą się w limicie.
"""

import argparse
import math
from pathlib import Path
import platform

import numpy as np

from host.config import load_config
from host.simulation.wires import SLACK
from studio3.routing import SEED, read_cases, search
from tools.gripper_report import wilson
from tools.spring_report import write

SCENES = Path(__file__).with_name("trudne_sceny.json")


def run(cfg, cases, seeds=3, seconds=30.0, seed=SEED):
    """Jeden wiersz na scenę i ziarno. Każde ziarno to jedna próba z własnym limitem czasu."""
    if not 1 <= seeds <= 100:
        raise ValueError("Liczba ziaren 1–100")
    for case in cases:
        for number in range(seed, seed + seeds):
            row = dict(
                scena=case.name,
                ziarno=number,
                znaleziono=0,
                limit_czasu=0,
                obliczenia_s=math.nan,
                ruch_s=math.nan,
                moment_kgf_cm=math.nan,
                odstep_mm=math.nan,
                skrocenie_proc=math.nan,
                powod="",
            )
            try:
                found = search(
                    cfg,
                    case.start,
                    case.goal,
                    case.objects,
                    margin=case.margin,
                    seed=number,
                    attempts=1,
                    seconds=seconds,
                    tooling=True,
                    slack=SLACK,
                )
            except ValueError as exc:
                row["powod"] = str(exc)
            else:
                first, best = found.candidates[0], found.best
                shortest = min(c.length for c in found.candidates)
                row.update(
                    znaleziono=1,
                    limit_czasu=int(found.timeout),
                    obliczenia_s=found.seconds,
                    ruch_s=best.trajectory.duration,
                    moment_kgf_cm=best.trajectory.peak,
                    odstep_mm=best.clearance,
                    skrocenie_proc=100 * (1 - shortest / first.length),
                )
            yield row


def report(folder, scenes=SCENES, seeds=3, seconds=30.0):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cases = read_cases(scenes)
    rows = []
    for row in run(load_config(), cases, seeds, seconds):
        rows.append(row)
        print(
            f"{row['scena']}, ziarno {row['ziarno']}: {'trasa' if row['znaleziono'] else row['powod']}",
            flush=True,
        )
    write(folder / "trasy.csv", list(rows[0]), [list(r.values()) for r in rows])
    lines = [
        "# Benchmark planera tras",
        "",
        f"{seeds} ziaren na scenę, limit {seconds:g} s na próbę, Python {platform.python_version()}, {platform.system()}.",
        "Wynik modelu bez próby na robocie.",
        "",
        "| Scena | Skuteczność (95%) | Obliczenia, mediana | Ruch, mediana | Moment barku | Najmniejszy odstęp | Skrócenie |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for case in cases:
        group = [r for r in rows if r["scena"] == case.name]
        good = [r for r in group if r["znaleziono"]]
        low, high = wilson(len(good), len(group))
        text = f"| {case.name} | {len(good)}/{len(group)} ({low:.0%}–{high:.0%}) |"
        if good:

            def middle(key, good=good):
                return float(np.median([r[key] for r in good]))

            gap = f"{min(r['odstep_mm'] for r in good):.0f} mm" if case.objects else "–"
            text += (
                f" {middle('obliczenia_s'):.1f} s | {middle('ruch_s'):.2f} s | {middle('moment_kgf_cm'):.1f} kgf·cm "
                f"| {gap} | {middle('skrocenie_proc'):.0f}% |"
            )
        else:
            text += " – | – | – | – | – |"
        lines.append(text)
    lines += [
        "",
        f"Trasa przerwana limitem czasu po znalezieniu: {sum(r['limit_czasu'] for r in rows)} z {len(rows)}.",
        "",
        "Plik trasy.csv: separator to średnik, znak dziesiętny to kropka.",
    ]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--scenes", type=Path, default=SCENES, help="plik JSON ze scenami")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=30.0, help="limit czasu jednej próby")
    args = parser.parse_args(argv)
    try:
        report(args.folder, args.scenes, args.seeds, args.seconds)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

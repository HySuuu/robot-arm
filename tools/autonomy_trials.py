"""Próby samodzielnego układania z wstrzykiwanymi awariami. Tylko symulacja, bez kamery i Uno.

python -m tools.autonomy_trials raport
python -m tools.autonomy_trials raport --random 500 --seed 3

Kod wyjścia 1 oznacza, że program zgłosił coś innego niż prawdziwy stan symulowanego stołu.
"""

import argparse
from pathlib import Path

import numpy as np

from host.config import load_config
from studio3.autonomy import Phase, Task
from studio3.autonomy_sim import Fault, Inject, World, quick_plan, table, truth
from tools.spring_report import write

CAMERA = (200.0, 0.0, 900.0)
PHASES = [p for p in Phase if p not in (Phase.OBSERVE, Phase.DONE, Phase.HALTED)]


def trial(cfg, inject=(), blocks=5, seed=0):
    world = World(cfg, table(blocks), CAMERA, inject=inject, seed=seed)
    task = Task(cfg, world, camera=CAMERA, planner=quick_plan)
    task.start()
    report = task.run()
    fired = any(left != i.times for i, left in world.inject)
    return dict(
        awaria=" + ".join(i.fault.name for i in inject) or "brak",
        faza=" + ".join(i.phase.name for i in inject),
        powtorzenia=" + ".join(str(i.times) for i in inject),
        wystapila=fired,
        ulozone=report["completed"],
        z=report["count"],
        wynik=report["failure"] or "UKOŃCZONE",
        niepewnosc=report["unknown"],
        w_szczekach=report["holding"],
        nieudane_proby=report["failed_attempts"],
        niezgodnosci="; ".join(truth(world, report)),
        opis=report["failure_text"],
    )


def matrix(cfg):
    """Każda awaria w każdej fazie, raz i bez końca. Zostają tylko pary, które mogły wystąpić."""
    yield trial(cfg)
    for fault in Fault:
        for phase in PHASES:
            for times in (1, 99):
                row = trial(cfg, [Inject(fault, phase, 2, times)])
                if row["wystapila"]:
                    yield row


def random_trials(cfg, count, seed=0):
    """Losowe zestawy do trzech awarii w różnych fazach i przy różnych klockach."""
    rng = np.random.default_rng(seed)
    faults, phases = list(Fault), PHASES
    for number in range(count):
        inject = [
            Inject(
                faults[rng.integers(len(faults))],
                phases[rng.integers(len(phases))],
                int(rng.integers(1, 5)),
                int(rng.integers(1, 4)),
            )
            for _ in range(rng.integers(1, 4))
        ]
        yield trial(cfg, inject, seed=seed + number)


def report(folder, count=200, seed=0):
    if not 0 <= count <= 100000:
        raise ValueError("Liczba losowych prób od 0 do 100000.")
    cfg = load_config()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows, drawn = list(matrix(cfg)), list(random_trials(cfg, count, seed))
    for name, data in (("awarie.csv", rows), ("losowe.csv", drawn)):
        if data:
            write(folder / name, list(data[0]), [list(r.values()) for r in data])
    wrong = [r for r in rows + drawn if r["niezgodnosci"]]
    lines = ["# Próby awarii", "", "Symulowany stół, 5 klocków, awaria przy drugim klocku. Bez kamery i ramienia.", "",
             "| Awaria | Faza | Jednorazowa | Powtarzana |", "|---|---|---|---|"]  # fmt: skip
    pairs = {}
    for r in rows[1:]:
        pairs.setdefault((r["awaria"], r["faza"]), {})[r["powtorzenia"]] = r
    for (fault, phase), found in pairs.items():
        cells = [
            f"{r['wynik']}, {r['ulozone']}/{r['z']}" if r else "–" for r in (found.get("1"), found.get("99"))
        ]
        lines.append(f"| {Fault[fault].value} | {Phase[phase].value} | {cells[0]} | {cells[1]} |")
    done = sum(r["wynik"] == "UKOŃCZONE" for r in drawn)
    lines += ["", f"Losowe zestawy awarii: {len(drawn)}, ukończone wieże: {done}, zatrzymane: {len(drawn) - done}.",
              f"Raporty niezgodne z prawdziwym stanem stołu: {len(wrong)} z {len(rows) + len(drawn)}."]  # fmt: skip
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines, wrong


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--random", type=int, default=200, help="Liczba losowych zestawów awarii")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        lines, wrong = report(args.folder, args.random, args.seed)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("\n".join(lines))
    for r in wrong:
        print(f"NIEZGODNE: {r['awaria']} / {r['faza']}: {r['niezgodnosci']}")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

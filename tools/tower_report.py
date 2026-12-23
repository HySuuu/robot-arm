"""Stabilność wieży z różnych klocków: podparcie, błędy odłożenia, losowe komplety i odstęp w warstwie.

python -m tools.tower_report raport --layers 6
python -m tools.tower_report raport --set docs/komplet_klockow.yaml --xy 0.5
python -m tools.tower_report raport --physics 40   (Python 3.11 i pybullet)

Wynik modelu. Nie łączy się z Uno i nie zastępuje próby na stole.
"""

import argparse
from dataclasses import asdict, replace
import math
from pathlib import Path

import numpy as np

from host.config import load_config
from host.simulation.stacking import Spread, nominal, read_set, robust_order, simulate, stack
from host.simulation.tower import layer_limit
from tools.gripper_report import wilson
from tools.spring_report import write

GAPS = (0.0, 0.5, 1.0, 1.5)
ERRORS = (0.2, 0.5, 1.0)
MINIMUM = 2.0
HEIGHTS = (16.0, 8.0)  # dno klocka nad miejscem przy otwarciu szczęk [mm], 16 stosuje program


def comma(value, digits=1):
    return "–" if not math.isfinite(value) else f"{value:.{digits}f}".replace(".", ",")


def share(good, count):
    low, high = wilson(good, count)
    return f"{good / count:.0%} ({low:.0%}–{high:.0%})"


def usual(count):
    """Kolejność obecnego planera: środek, potem boki."""
    return [3 * layer + c for layer in range((count + 2) // 3) for c in (1, 0, 2)][:count]


def report(folder, layers=6, samples=500, spread=None, pieces=None, seed=0, physics=0):
    spread = spread or Spread()
    cfg = load_config()
    size, most = cfg.block, layer_limit(cfg)
    if not 1 <= layers <= most:
        raise ValueError(f"Zasięg ramienia pozwala na 1–{most} warstw.")
    if not 20 <= samples <= 100000 or not 0 <= physics <= 1000:
        raise ValueError("Wymagane 20–100000 prób statyki i najwyżej 1000 prób fizyki.")
    count = 3 * layers if pieces is None else min(3 * layers, len(pieces))
    order = usual(count)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    history, tower = stack(order, pieces[:count] if pieces else nominal(count, size), size)
    lines = ["# Stabilność wieży", "",
             f"{count} klocków, {samples} prób, ziarno {seed}. Wynik modelu, bez próby na stole.", "",
             "## Podparcie bez błędów odłożenia", "",
             "| Warstwa | Masa od tej warstwy w górę [g] | Środek masy X, Y [mm] | Zapas do krawędzi [mm] |",
             "|---:|---:|---|---:|"]  # fmt: skip
    supports = tower.supports()
    for s in supports:
        lines.append(
            f"| {s.layer + 1} | {comma(s.mass_g)} | {comma(s.center[0])}; {comma(s.center[1])} | {comma(s.margin)} |"
        )
    write(folder / "podparcie.csv", ["warstwa", "x_mm", "y_mm"],
          [[s.layer + 1, *map(float, p)] for s in supports if s.polygon is not None for p in s.polygon])  # fmt: skip

    margins, _ = simulate(order, size, spread, samples, seed, pieces)
    kind = "podany komplet" if pieces else "losowe komplety"
    lines += ["", f"## Błędy odłożenia, {kind}", "", "Rozrzuty (odchylenie standardowe): "
              + ", ".join(f"{k} {comma(v, 2)}" for k, v in asdict(spread).items()) + ".", "",
              "| Klocków | Stabilna przez cały czas | Zapas co najmniej 2 mm | 5. percentyl zapasu [mm] | Mediana [mm] |",
              "|---:|---:|---:|---:|---:|"]  # fmt: skip
    for n in sorted({*range(3, count + 1, 3), count}):
        m = margins[:, n - 1]
        finite = np.maximum(m, -1e3)
        lines.append(f"| {n} | {share(int((m > 0).sum()), samples)} | {share(int((m >= MINIMUM).sum()), samples)} "
                     f"| {comma(np.percentile(finite, 5))} | {comma(np.median(finite))} |")  # fmt: skip
    write(folder / "zapasy.csv", ["proba", *(f"po_{n + 1}" for n in range(count))],
          [[k, *map(float, row)] for k, row in enumerate(margins)])  # fmt: skip

    best, _ = robust_order(count, size, spread, pieces, seed=seed)
    # Porównanie na innych losowaniach niż te, na których szukano kolejności.
    pair = [simulate(o, size, spread, samples, seed + 1, pieces)[0][:, -1] for o in (order, best)]
    lines += [
        "",
        "## Kolejność budowy",
        "",
        "| Kolejność pól | Stabilna | 5. percentyl zapasu [mm] |",
        "|---|---:|---:|",
    ]
    for name, o, m in zip(("obecna", "beam search"), (order, best), pair):
        lines.append(f"| {name}: {' '.join(str(i + 1) for i in o)} | {share(int((m > 0).sum()), samples)} "
                     f"| {comma(np.percentile(np.maximum(m, -1e3), 5))} |")  # fmt: skip

    lines += ["", "## Najechanie na sąsiada", "",
              "Udział wież, w których choć jeden klocek trafia nad sąsiada z tej samej warstwy. "
              "Statyka tego nie liczy, a w symulacji fizyki taki klocek zwykle staje na krawędzi.", "",
              "| Odstęp w warstwie [mm] | " + " | ".join(f"błąd XY {comma(e)} mm" for e in ERRORS) + " |",
              "|---:|" + "---:|" * len(ERRORS)]  # fmt: skip
    for gap in GAPS:
        cells = []
        for error in ERRORS:
            other = replace(spread, xy_mm=error)
            hits = (
                simulate(order, replace(size, gap_mm=gap), other, max(100, samples // 5), seed, pieces)[1] > 0
            )
            cells.append(f"{hits.mean():.0%}")
        lines.append(f"| {comma(gap)} | " + " | ".join(cells) + " |")

    if physics:
        try:
            import pybullet  # noqa: F401
        except ImportError as exc:
            raise ValueError("Brakuje pybullet. Zainstaluj requirements-physics.txt w Pythonie 3.11") from exc
        from studio3.placing import series

        lines += ["", "## Otwarcie szczęk i wycofanie", "",
                  f"PyBullet, {physics} odłożeń ostatniego klocka drugiej warstwy na wariant, błąd XY {comma(spread.xy_mm)} mm.", "",
                  "| Wysokość puszczenia [mm] | Odstęp [mm] | Klocek leży płasko, wieża bez zmian | Największy ruch wieży [mm] | Szczęki dotknęły wieży |",
                  "|---:|---:|---:|---:|---:|"]  # fmt: skip
        found = []
        for height, gap in [(h, g) for h in HEIGHTS for g in GAPS]:
            rows = list(series(physics, spread, replace(size, gap_mm=gap), seed, height_mm=height))
            found += [dict(wysokosc_mm=height, odstep_mm=gap, **r) for r in rows]
            touched = sum(r["kontakt_otwarcia"] > 0 or r["kontakt_wycofania"] > 0 for r in rows)
            lines.append(f"| {comma(height, 0)} | {comma(gap)} | {share(sum(r['dobrze'] for r in rows), physics)} "
                         f"| {comma(max(r['ruch_wiezy_mm'] for r in rows), 2)} | {touched} z {physics} |")  # fmt: skip
        write(folder / "odlozenia.csv", list(found[0]), [list(r.values()) for r in found])
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--set", type=Path, help="Zmierzony komplet YAML, w kolejności podawania")
    parser.add_argument("--layers", type=int, default=6)
    parser.add_argument("--samples", type=int, default=500)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--xy", type=float, default=Spread.xy_mm, help="Błąd odłożenia, odchylenie na oś [mm]"
    )
    parser.add_argument("--turn", type=float, default=Spread.turn_deg, help="Błąd kąta, odchylenie [°]")
    parser.add_argument("--physics", type=int, default=0, help="Liczba prób PyBullet na wariant")
    args = parser.parse_args(argv)
    try:
        cfg = load_config()
        pieces = read_set(args.set.read_text(encoding="utf-8"), cfg.block) if args.set else None
        spread = Spread(xy_mm=args.xy, turn_deg=args.turn)
        lines = report(args.folder, args.layers, args.samples, spread, pieces, args.seed, args.physics)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("\n".join(lines))


if __name__ == "__main__":
    main()

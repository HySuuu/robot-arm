"""Opóźnienie od odebrania klatki do jej narysowania. Nie obejmuje kamery ani monitora."""

import argparse
from collections import deque
import csv
import io
from pathlib import Path

import numpy as np

STAGES = ("oczekiwanie", "analiza", "rysowanie", "razem")
LIMIT = 5000  # ostatnie klatki


class Latency:
    def __init__(self):
        self.rows = deque(maxlen=LIMIT)

    def add(self, read_ns, start_ns, ready_ns, shown_ns):
        """Czasy z perf_counter_ns: odczyt, początek analizy, gotowy obraz, koniec rysowania."""
        times = (read_ns, start_ns, ready_ns, shown_ns)
        if list(times) != sorted(times):
            raise ValueError("Czasy klatki nie rosną.")
        steps = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
        self.rows.append((*steps, (shown_ns - read_ns) / 1e6))

    def report(self):
        """p50, p95 i maksimum w ms dla każdego etapu oraz liczba próbek."""
        if not self.rows:
            return dict(n=0)
        data = np.asarray(self.rows)
        p50, p95 = np.percentile(data, [50, 95], axis=0)
        return dict(
            n=len(data),
            **{
                name: dict(p50=float(p50[i]), p95=float(p95[i]), maks=float(data[:, i].max()))
                for i, name in enumerate(STAGES)
            },
        )

    def csv(self):
        text = io.StringIO()
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow([f"{name}_ms" for name in STAGES])
        writer.writerows([f"{v:.3f}" for v in row] for row in self.rows)
        return text.getvalue()

    def __str__(self):
        r = self.report()
        if not r["n"]:
            return "Brak próbek opóźnienia"
        total = r["razem"]
        return f"Klatka → ekran p50 {total['p50']:.0f} ms • p95 {total['p95']:.0f} ms • n={r['n']}"


def load(path):
    """Czyta CSV zapisany przez okno Wizja."""
    with open(path, encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    if not rows or rows[0] != [f"{name}_ms" for name in STAGES]:
        raise ValueError("To nie jest plik opóźnień ze Studio.")
    out = Latency()
    out.rows = deque(tuple(float(v) for v in row) for row in rows[1:])
    if any(len(row) != len(STAGES) or not np.all(np.isfinite(row)) for row in out.rows):
        raise ValueError("Uszkodzony wiersz pliku opóźnień.")
    return out


def plot(latency, path):
    """Histogram czasu od odczytu klatki do ekranu. Wymaga matplotlib."""
    from matplotlib.figure import Figure

    total = np.asarray(latency.rows)[:, -1]
    r = latency.report()
    fig = Figure(figsize=(7, 4), dpi=150, layout="constrained")
    ax = fig.subplots()
    ax.hist(total, bins=min(40, max(5, int(len(total) ** 0.5))), color="#2a78d6", edgecolor="white", linewidth=1)
    top = ax.get_ylim()[1]
    ax.set_ylim(0, top * 1.2)
    for row, name in enumerate(("p50", "p95")):
        value = r["razem"][name]
        ax.axvline(value, color="#52514e", linewidth=1.5, linestyle="--" if row else "-")
        ax.annotate(
            f"{name} {value:.1f} ms",
            (value, top * (1.13 - 0.09 * row)),
            xytext=(4, 0),
            textcoords="offset points",
            color="#0b0b0b",
        )
    ax.set(xlabel="Od odczytu klatki do ekranu [ms]", ylabel="Liczba klatek")
    ax.set_title(f"Opóźnienie podglądu, n={r['n']}", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path)


def main(argv=None):
    p = argparse.ArgumentParser(description="Raport opóźnień z CSV")
    p.add_argument("csv", type=Path)
    p.add_argument("--plot", type=Path, help="zapisz histogram PNG")
    args = p.parse_args(argv)
    try:
        data = load(args.csv)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    r = data.report()
    print(f"Próbki: {r['n']}")
    if not r["n"]:
        return 1
    for name in STAGES:
        v = r[name]
        print(f"{name:12} p50 {v['p50']:7.2f} ms   p95 {v['p95']:7.2f} ms   maks {v['maks']:7.2f} ms")
    if args.plot:
        try:
            plot(data, args.plot)
        except ImportError:
            p.error("Wykres wymaga matplotlib: python -m pip install matplotlib")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

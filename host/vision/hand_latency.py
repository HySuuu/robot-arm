"""Opóźnienie od odebrania klatki z dłonią do ramki USB i do narysowanego modelu.

Nie obejmuje naświetlania i bufora kamery ani wyświetlenia na monitorze. Sposób pomiaru całości
telefonem opisuje docs/75_gesty.md.
"""

from collections import deque
import csv
from pathlib import Path
from time import perf_counter_ns

import numpy as np

STAGES = ("dłoń", "kąty", "USB", "model")
LIMIT = 9000


class Frame:
    """Czasy jednej klatki z perf_counter_ns. Etap bez wpisu się nie odbył, np. bez portu nie ma USB."""

    def __init__(self, read_ns=None):
        self.read_ns = perf_counter_ns() if read_ns is None else read_ns
        self.times = {}

    def mark(self, stage, now_ns=None):
        now = perf_counter_ns() if now_ns is None else now_ns
        if stage not in STAGES or now < max([self.read_ns, *list(self.times.values())]):
            raise ValueError(f"Błędny etap lub czas klatki: {stage}")
        self.times.setdefault(stage, now)

    def ms(self, stage):
        return (self.times[stage] - self.read_ns) / 1e6 if stage in self.times else None


class HandLatency:
    def __init__(self):
        self.rows = deque(maxlen=LIMIT)

    def add(self, frame):
        self.rows.append(frame)

    def report(self):
        """Czas od odebrania klatki: etap → liczba próbek, p50, p95 i maksimum w ms."""
        result = {}
        rows = list(self.rows)
        for name in STAGES:
            values = [v for row in rows if (v := row.ms(name)) is not None]
            if values:
                p50, p95 = np.percentile(values, [50, 95])
                result[name] = dict(n=len(values), p50=float(p50), p95=float(p95), max=max(values))
        return result

    def __str__(self):
        rows = self.report()
        if not rows:
            return "Brak próbek opóźnienia"
        return "Opóźnienie p50/p95: " + ", ".join(f"{k} {r['p50']:.0f}/{r['p95']:.0f} ms" for k, r in rows.items())

    def save(self, path: Path):
        with Path(path).open("w", encoding="utf-8-sig", newline="") as file:
            out = csv.writer(file, delimiter=";")
            out.writerow(["klatka_ns", *(f"{name}_ms" for name in STAGES)])
            for row in list(self.rows):
                values = [row.ms(name) for name in STAGES]
                out.writerow([row.read_ns, *("" if v is None else f"{v:.3f}" for v in values)])

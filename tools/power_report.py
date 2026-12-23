"""Prąd serw przypisany do fazy ruchu i ocena pomiarów elektroniki. Nie łączy się z Uno.

python -m tools.power_report --prad prad.csv --ruch studio.csv --arkusz moje_pomiary.csv

prad.csv: czas_s;prad_A i opcjonalnie napiecie_V, z rejestratora.
studio.csv: eksport CSV z panelu Diagnostyka w Studio R2.
Arkusz: docs/pomiary_elektroniki.csv, opis: docs/59_pomiary.md.
"""

import argparse
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np

from host.config import load_config

STEP = 0.02  # s, wspólna siatka czasu
MOVING = 2.0  # °/s
MATCH = 0.5  # najmniejsza korelacja prądu z ruchem uznawana za dopasowanie
JAWS = ("chwytak • zamykanie", "chwytak • otwieranie")
SHEET = ["pomiar", "punkt", "wartosc", "minimum", "maksimum", "zrodlo_limitu", "uwagi"]


def table(path, required):
    """Kolumny liczbowe pliku CSV ze średnikiem. Puste pole to NaN."""
    rows = list(csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    if len(rows) < 10 or not set(required) <= set(rows[0]):
        raise ValueError(f"{Path(path).name}: potrzeba co najmniej 10 wierszy i kolumn {', '.join(required)}")
    try:
        data = {
            k: np.array([float((r[k] or "nan").replace(",", ".")) for r in rows])
            for k in rows[0] if k in required or k == "napiecie_V"
        }  # fmt: skip
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"{Path(path).name}: błędna liczba w pliku") from exc
    time = data["czas_s"]
    if not np.isfinite(time).all() or np.any(np.diff(time) <= 0):
        raise ValueError(f"{Path(path).name}: czas musi stale rosnąć")
    return data


def read_power(path):
    data = table(path, ("czas_s", "prad_A"))
    if not np.isfinite(data["prad_A"]).all():
        raise ValueError("Brak wartości prądu w części wierszy")
    return data


def read_motion(path):
    """Czas i kąty wysłane przez Uno. Wiersze bez świeżej pozycji są pomijane."""
    names = [f"uno_zadane_deg_{i}" for i in range(6)]
    data = table(path, ("czas_s", *names))
    angles = np.column_stack([data[n] for n in names])
    fresh = np.isfinite(angles).all(axis=1)
    if fresh.sum() < 10:
        raise ValueError("Za mało pozycji z Uno. Podczas zapisu Studio musi być połączone przez USB")
    return data["czas_s"][fresh], angles[fresh]


def speeds(time, angles, grid):
    """Prędkości osi [°/s] na siatce czasu."""
    q = np.column_stack([np.interp(grid, time, a) for a in angles.T])
    return np.gradient(q, STEP, axis=0)


def align(power, time, angles, window=30.0):
    """Przesunięcie dodawane do czasu prądu i korelacja z ruchem. Zakłada równy bieg obu zegarów."""
    grid = np.arange(time[0], time[-1], STEP)
    motion = np.abs(speeds(time, angles, grid))
    motion = motion[:, motion.std(axis=0) > 1e-9]
    if not motion.size:
        raise ValueError("W zapisie nie ma ruchu, więc nie da się dopasować czasu")
    start, clock = power["czas_s"][0], power["czas_s"] - power["czas_s"][0]

    def fit(shift):
        """Korelacja wielokrotna prądu z prędkościami osi. Każda oś może pobierać inny prąd."""
        inside = (grid >= time[0] + shift) & (grid <= time[0] + shift + clock[-1])
        if inside.sum() * STEP < 3 or inside.sum() < 0.5 * min(len(grid), clock[-1] / STEP):
            return 0.0
        current = np.interp(grid[inside] - time[0] - shift, clock, power["prad_A"])
        current = current - current.mean()
        moving = motion[inside] - motion[inside].mean(axis=0)
        if current @ current < 1e-9:
            return 0.0
        # Prąd nie maleje od ruchu, więc osie z ujemnym współczynnikiem nie liczą się do dopasowania.
        used = np.linalg.lstsq(moving, current, rcond=None)[0] > 0
        rest = current - moving[:, used] @ np.linalg.lstsq(moving[:, used], current, rcond=None)[0]
        return math.sqrt(max(0.0, 1 - rest @ rest / (current @ current)))

    rough = max(np.arange(-window, window + 0.05, 0.1), key=fit)
    shift = max(np.arange(rough - 0.12, rough + 0.12, STEP), key=fit)
    return float(time[0] + shift - start), fit(shift)


def phases(speed, direction=1):
    """Nazwa fazy każdej próbki według poruszających się osi."""
    moving = np.abs(speed) > MOVING
    base, arm = moving[:, 0], moving[:, 1:4].any(axis=1)
    jaws = np.where(speed[:, 5] * direction < 0, *JAWS)
    names = np.full(len(speed), "postój", dtype=object)
    names[moving[:, 4]] = "obrót chwytaka"
    names[moving[:, 5]] = jaws[moving[:, 5]]
    names[arm] = "ramię"
    names[base] = "podstawa"
    names[base & arm] = "podstawa i ramię"
    return names


def by_phase(power, time, angles, offset, direction=1):
    """Statystyka prądu dla każdej fazy, z oryginalnych próbek rejestratora."""
    clock = power["czas_s"] + offset
    inside = (clock >= time[0]) & (clock <= time[-1])
    if inside.sum() < 10:
        raise ValueError("Zapisy prądu i ruchu nie nakładają się w czasie")
    grid = np.arange(time[0], time[-1] + STEP, STEP)
    names = phases(speeds(time, angles, grid), direction)
    index = np.clip(np.rint((clock[inside] - grid[0]) / STEP).astype(int), 0, len(grid) - 1)
    label = names[index]
    current = power["prad_A"][inside]
    weight = np.gradient(clock[inside])
    voltage = power.get("napiecie_V")
    result = {}
    for name in dict.fromkeys(label):
        mask = label == name
        row = dict(
            czas_s=float(weight[mask].sum()),
            srednia_A=float(np.average(current[mask], weights=weight[mask])),
            p95_A=float(np.percentile(current[mask], 95)),
            maks_A=float(current[mask].max()),
            n=int(mask.sum()),
        )
        if voltage is not None and np.isfinite(voltage[inside][mask]).any():
            row["min_V"] = float(np.nanmin(voltage[inside][mask]))
        result[name] = row
    return result


@dataclass
class Check:
    name: str
    value: float | None
    low: float | None
    high: float | None
    source: str

    @property
    def verdict(self):
        if self.value is None:
            return "brak pomiaru"
        if self.low is None and self.high is None:
            return "brak limitu"
        if (self.low is not None and self.value < self.low) or (
            self.high is not None and self.value > self.high
        ):
            return "PRZEKROCZENIE"
        return "w granicy"

    @property
    def margin(self):
        """Zapas do bliższego limitu w jednostce pomiaru."""
        if self.value is None:
            return None
        ends = [self.value - self.low] if self.low is not None else []
        ends += [self.high - self.value] if self.high is not None else []
        return min(ends, default=None)


def read_sheet(path):
    reader = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [n.strip() for n in reader.fieldnames or []] != SHEET:
        raise ValueError(f"Pierwszy wiersz arkusza musi mieć postać {';'.join(SHEET)}")
    checks, labels = [], {}
    for line, row in enumerate(reader, 2):
        kind, point = row["pomiar"].strip(), row["punkt"].strip()
        if kind == "model":
            labels[point] = row["wartosc"].strip()
            continue
        numbers = []
        for key in ("wartosc", "minimum", "maksimum"):
            text = (row[key] or "").strip().replace(",", ".")
            try:
                value = float(text) if text else None
            except ValueError:
                value = math.nan
            if value is not None and not math.isfinite(value):
                raise ValueError(f"Wiersz {line}: „{text}” nie jest liczbą")
            numbers.append(value)
        checks.append(Check(f"{kind} • {point}", *numbers, (row["zrodlo_limitu"] or "").strip()))
    return checks, labels


def recorded(power, cfg):
    """Prąd i napięcie z rejestratora względem najsłabszego elementu toru."""
    name, limit = cfg.power.weakest
    checks = [Check("prąd • największy w cyklu", float(power["prad_A"].max()), None, limit, name)]
    voltage = power.get("napiecie_V")
    if voltage is not None and np.isfinite(voltage).any():
        checks.append(
            Check("napięcie • najmniejsze w cyklu", float(np.nanmin(voltage)), 4.8, None, "karta Joy-IT")
        )
    return checks


def ready(checks, labels):
    """Czy komplet danych mieści się w limitach. Nie zastępuje decyzji uprawnionej osoby."""
    return bool(checks) and all(c.verdict == "w granicy" for c in checks) and all(labels.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--prad", type=Path)
    parser.add_argument("--ruch", type=Path)
    parser.add_argument("--arkusz", type=Path)
    parser.add_argument(
        "--przesuniecie", type=float, help="sekundy dodawane do czasu prądu zamiast dopasowania"
    )
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    if not (args.prad or args.arkusz) or (args.ruch and not args.prad):
        parser.error("Podaj --prad, --arkusz albo oba. --ruch wymaga --prad")
    cfg = load_config()
    checks, labels, result = [], {}, {}
    try:
        if args.arkusz:
            checks, labels = read_sheet(args.arkusz)
        if args.prad:
            power = read_power(args.prad)
            checks += recorded(power, cfg)
            rate = 1 / float(np.median(np.diff(power["czas_s"])))
            if rate < 1000:
                print(
                    f"UWAGA Rejestrator zapisuje {rate:.0f} próbek/s. Krótkie szczyty rozruchu mogą być pominięte."
                )
        if args.ruch:
            time, angles = read_motion(args.ruch)
            offset, match = (
                (args.przesuniecie, None) if args.przesuniecie is not None else align(power, time, angles)
            )
            if match is not None and match < MATCH:
                raise ValueError(f"Nie dopasowano czasu, korelacja {match:.2f}. Podaj --przesuniecie")
            result = dict(
                przesuniecie_s=offset, korelacja=match,
                fazy=by_phase(power, time, angles, offset, cfg.gripper.direction),
            )  # fmt: skip
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if result:
        print(
            f"Przesunięcie czasu {offset:+.2f} s"
            + (f", korelacja {match:.2f}" if match is not None else ", ręczne")
        )
        for name, r in result["fazy"].items():
            volts = f", min. {r['min_V']:.2f} V" if "min_V" in r else ""
            print(
                f"  {name}: {r['czas_s']:.1f} s, średnio {r['srednia_A']:.2f} A, p95 {r['p95_A']:.2f} A, maks. {r['maks_A']:.2f} A{volts}"
            )
    for point, text in labels.items():
        print(f"model • {point}: {text or 'brak wpisu'}")
    for c in checks:
        value = "–" if c.value is None else f"{c.value:g}"
        margin = "" if c.margin is None else f", zapas {c.margin:+.2f}"
        print(f"{c.name}: {value} • {c.verdict}{margin}")
    good = ready(checks, labels) and bool(args.arkusz) and bool(args.prad)
    print(
        "Komplet pomiarów w podanych limitach. O dopuszczeniu decyduje osoba z odpowiednimi kwalifikacjami."
        if good else "Brak podstaw do dopuszczenia zasilania. Uzupełnij lub popraw powyższe punkty."
    )  # fmt: skip
    if args.json:
        rows = [
            dict(
                nazwa=c.name,
                wartosc=c.value,
                minimum=c.low,
                maksimum=c.high,
                zrodlo=c.source,
                wynik=c.verdict,
            )
            for c in checks
        ]
        args.json.write_text(
            json.dumps(
                dict(ruch=result, modele=labels, pomiary=rows, komplet=good), ensure_ascii=False, indent=2
            ),
            encoding="utf-8",
        )
    return good


if __name__ == "__main__":
    main()

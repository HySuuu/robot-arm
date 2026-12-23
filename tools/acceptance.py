"""Podsumowanie odbioru prototypu i powtarzalności ramienia z arkuszy. Nie łączy się z Uno.

python -m tools.acceptance odbior moj_odbior.csv
python -m tools.acceptance powtarzalnosc moje_cykle.csv --json wynik.json

Puste arkusze: docs/odbior_prototypu.csv i docs/powtarzalnosc.csv, opis: docs/76_odbior_koncowy.md.
Program tylko liczy. Dopuszczenie prototypu to decyzja osoby, która podpisuje arkusz.
"""

import argparse
import csv
from datetime import date
import json
import math
from pathlib import Path

import numpy as np

SHEET = ["grupa", "punkt", "wymaganie", "wynik", "minimum", "maksimum", "osoba", "data", "uwagi"]
CYCLES = ["punkt", "cykl", "zadane_x", "zadane_y", "zadane_z", "x", "y", "z"]
FULL = 30  # cykli na punkt według ISO 9283
ENOUGH = 10


def rows(path, columns):
    text = Path(path).read_text(encoding="utf-8-sig")
    reader = csv.DictReader(text.splitlines(), delimiter=";")
    if reader.fieldnames != columns:
        raise ValueError(f"Kolumny arkusza: {';'.join(columns)}")
    data = list(reader)
    if not data or any(None in r or None in r.values() for r in data):
        raise ValueError("Pusty arkusz albo wiersz z inną liczbą kolumn")
    return [{k: v.strip() for k, v in r.items()} for r in data]


def number(text):
    value = float(text.replace(",", "."))
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def judge(row):
    """brak, tak albo nie. Punkt z limitem wymaga liczby, pozostałe słowa tak lub nie."""
    limits = [row["minimum"], row["maksimum"]]
    if not row["wynik"]:
        return "brak"
    if not any(limits):
        if row["wynik"].lower() not in ("tak", "nie"):
            raise ValueError(f"{row['punkt']}: wpisz tak albo nie")
        good = row["wynik"].lower() == "tak"
    else:
        try:
            value = number(row["wynik"])
            low, high = (number(t) if t else None for t in limits)
        except ValueError as exc:
            raise ValueError(f"{row['punkt']}: wynik i limity muszą być liczbami") from exc
        good = (low is None or value >= low) and (high is None or value <= high)
    if not good:
        return "nie"
    # Wynik bez osoby i daty nie jest potwierdzony.
    if not row["osoba"] or not row["data"]:
        return "brak"
    try:
        date.fromisoformat(row["data"])
    except ValueError as exc:
        raise ValueError(f"{row['punkt']}: data w postaci 2027-01-31") from exc
    return "tak"


def acceptance(path):
    data = rows(path, SHEET)
    points = [(r["grupa"], r["punkt"]) for r in data]
    if len(set(points)) != len(points):
        raise ValueError("Punkt powtarza się w arkuszu")
    template = Path(__file__).resolve().parents[1] / "docs/odbior_prototypu.csv"
    missing = [p for r in rows(template, SHEET) if (p := (r["grupa"], r["punkt"])) not in points]
    if missing:
        raise ValueError("W arkuszu brakuje punktów: " + ", ".join(p for _, p in missing))
    result = {(g, p): judge(r) for (g, p), r in zip(points, data)}
    count = {k: sum(v == k for v in result.values()) for k in ("tak", "nie", "brak")}
    return dict(
        **count,
        niespelnione=[f"{g} • {p}" for (g, p), v in result.items() if v == "nie"],
        bez_wyniku=[f"{g} • {p}" for (g, p), v in result.items() if v == "brak"],
        komplet=count["tak"] == len(result),
    )


def repeatability(path, seed=0):
    """Dokładność AP i powtarzalność RP pozycji według ISO 9283, osobno dla każdego punktu [mm]."""
    groups = {}
    for r in rows(path, CYCLES):
        if not any((r["x"], r["y"], r["z"])):
            continue
        try:
            goal, found = (tuple(number(r[a + k]) for k in "xyz") for a in ("zadane_", ""))
            cycle = int(r["cykl"])
        except ValueError as exc:
            raise ValueError(f"{r['punkt']}, cykl {r['cykl']}: brak liczby lub błędna liczba") from exc
        groups.setdefault(r["punkt"], []).append((cycle, goal, found))
    if not groups:
        raise ValueError("Arkusz nie ma jeszcze pomiarów")
    rng = np.random.default_rng(seed)
    report = {}
    for name, items in groups.items():
        items.sort()
        if len({c for c, _, _ in items}) != len(items):
            raise ValueError(f"{name}: powtórzony numer cyklu")
        if len({g for _, g, _ in items}) != 1:
            raise ValueError(f"{name}: punkt zadany zmienia się między cyklami")
        if len(items) < ENOUGH:
            raise ValueError(f"{name}: {len(items)} cykli, potrzeba co najmniej {ENOUGH}")
        xyz = np.array([f for _, _, f in items])
        goal = np.array(items[0][1])

        def spread(points):
            away = np.linalg.norm(points - points.mean(axis=0), axis=1)
            return away.mean() + 3 * away.std(ddof=1)

        boot = [spread(xyz[rng.integers(0, len(xyz), len(xyz))]) for _ in range(1000)]
        half = len(xyz) // 2
        report[name] = dict(
            cykle=len(xyz),
            dokladnosc_AP_mm=float(np.linalg.norm(xyz.mean(axis=0) - goal)),
            odchylka_xyz_mm=(xyz.mean(axis=0) - goal).tolist(),
            powtarzalnosc_RP_mm=float(spread(xyz)),
            RP_95_mm=np.percentile(boot, [2.5, 97.5]).tolist(),
            dryf_mm=float(np.linalg.norm(xyz[half:].mean(axis=0) - xyz[:half].mean(axis=0))),
        )
    short = [n for n, r in report.items() if r["cykle"] < FULL]
    notes = [f"Mniej niż {FULL} cykli: {', '.join(short)}. Wynik jest orientacyjny."] if short else []
    return dict(
        punkty=report,
        AP_max_mm=max(r["dokladnosc_AP_mm"] for r in report.values()),
        RP_max_mm=max(r["powtarzalnosc_RP_mm"] for r in report.values()),
        uwagi=notes,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("rodzaj", choices=("odbior", "powtarzalnosc"))
    parser.add_argument("arkusz", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    try:
        report = acceptance(args.arkusz) if args.rodzaj == "odbior" else repeatability(args.arkusz)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.rodzaj == "odbior":
        print(
            f"Spełnione {report['tak']}, niespełnione {report['nie']}, bez wyniku lub podpisu {report['brak']}"
        )
        for title in ("niespelnione", "bez_wyniku"):
            print(
                "".join(f"  {'NIE ' if title == 'niespelnione' else 'BRAK'} {p}\n" for p in report[title]),
                end="",
            )
        print("Arkusz jest kompletny. Decyzję o dopuszczeniu podejmuje osoba odbierająca." if report["komplet"]
              else "Prototyp niedopuszczony.")  # fmt: skip
    else:
        for name, r in report["punkty"].items():
            low, high = r["RP_95_mm"]
            print(f"{name}: {r['cykle']} cykli, dokładność {r['dokladnosc_AP_mm']:.2f} mm, powtarzalność "
                  f"{r['powtarzalnosc_RP_mm']:.2f} mm (95%: {low:.2f}–{high:.2f}), dryf {r['dryf_mm']:.2f} mm")  # fmt: skip
        print("\n".join(report["uwagi"]))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if args.rodzaj == "powtarzalnosc" or report["komplet"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

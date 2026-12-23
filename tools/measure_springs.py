"""Parametry sprężyn barku z arkusza pomiarowego. Nie łączy się z Uno.

python -m tools.measure_springs moj_pomiar.csv --json sprezyny.json

Pusty arkusz: docs/pomiar_sprezyn.csv, sposób pomiaru: docs/57_sprezyny.md.
"""

import argparse
import csv
from dataclasses import asdict
import json
import math
from pathlib import Path

import numpy as np

from host.config.models import SpringConfig, SpringsConfig
from host.simulation.springs import hooks, tension, turning_angle

FIELDS = ["wielkosc", "sprezyna", "x", "y"]
SINGLE = {"swobodna": 1, "dopuszczalna": 1, "zaczep_ramie": 2, "zaczep_wspornik": 2}
REPEATED = ("sila", "rozstaw")
WORKING = (15, 150)  # zakres barku w stopniach
CALIPER = 2.0  # mm, dopuszczalna różnica rozstawu zaczepów


def number(text, line):
    text = (text or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"Wiersz {line}: „{text}” nie jest liczbą")
    return value


def read(path):
    """Wartości z arkusza według sprężyny. Pusty wiersz siły lub rozstawu jest pomijany."""
    text = Path(path).read_text(encoding="utf-8-sig")
    table = csv.DictReader(text.splitlines(), delimiter=";")
    if [name.strip() for name in table.fieldnames or []][:4] != FIELDS:
        raise ValueError(f"Pierwszy wiersz arkusza musi zawierać {';'.join(FIELDS)}")
    data = {side: {name: [] for name in REPEATED} for side in "AB"}
    for line, row in enumerate(table, 2):
        name, side = (row["wielkosc"] or "").strip(), (row["sprezyna"] or "").strip().upper()
        if not name:
            continue
        if side not in data or name not in (*SINGLE, *REPEATED):
            raise ValueError(f"Wiersz {line}: nieznana wielkość lub sprężyna")
        x, y = number(row["x"], line), number(row["y"], line)
        if name in SINGLE:
            values = (x, y)[: SINGLE[name]]
            if None in values:
                if name == "dopuszczalna":
                    continue
                raise ValueError(f"Wiersz {line}: brak wyniku {name}, sprężyna {side}")
            if name in data[side]:
                raise ValueError(f"Wiersz {line}: {name} podano dwa razy")
            data[side][name] = values
        elif y is not None:
            if x is None:
                raise ValueError(f"Wiersz {line}: brak wartości x")
            data[side][name].append((x, y))
        elif x is not None and name == "sila":
            raise ValueError(f"Wiersz {line}: brak siły")
    for side, values in data.items():
        missing = [n for n in SINGLE if n != "dopuszczalna" and n not in values]
        if missing:
            raise ValueError(f"Sprężyna {side}: brak {', '.join(missing)}")
    return data


def fit(points, free):
    """Prosta siła–długość metodą najmniejszych kwadratów i macierz kowariancji."""
    length, force = np.array(points, float).reshape(-1, 2).T
    if len(length) < 5 or np.ptp(length) < 20:
        raise ValueError("Podaj co najmniej 5 pomiarów siły na odcinku co najmniej 20 mm")
    if length.min() <= free or force.min() <= 0:
        raise ValueError("Każdy pomiar siły musi dotyczyć rozciągniętej sprężyny")
    design = np.column_stack([np.ones(len(length)), length - free])
    (start, rate), *_ = np.linalg.lstsq(design, force, rcond=None)
    residual = force - design @ (start, rate)
    if rate <= 0 or start < 0:
        raise ValueError("Pomiary nie pasują do sprężyny naciągowej, sprawdź długości i siły")
    variance = residual @ residual / (len(length) - 2)
    return dict(
        force_n=float(start),
        rate_n_mm=float(rate),
        covariance=(variance * np.linalg.inv(design.T @ design)).tolist(),
        r2=float(1 - residual @ residual / np.sum((force - force.mean()) ** 2)),
        max_error_n=float(np.abs(residual).max()),
        points=len(length),
        range_mm=[float(length.min()), float(length.max())],
    )


def evaluate(data):
    """Sekcja springs, dopasowanie i uwagi do pomiaru."""
    sides, fits, notes = {}, {}, []
    for side in "AB":
        values = data[side]
        try:
            result = fit(values["sila"], values["swobodna"][0])
        except ValueError as exc:
            raise ValueError(f"Sprężyna {side}: {exc}") from exc
        spring = SpringConfig(
            free_mm=values["swobodna"][0],
            force_n=round(result["force_n"], 4),
            rate_n_mm=round(result["rate_n_mm"], 5),
            arm_mm=values["zaczep_ramie"],
            bracket_mm=values["zaczep_wspornik"],
        )
        if math.hypot(*spring.arm_mm) <= math.hypot(*spring.bracket_mm):
            raise ValueError(f"Sprężyna {side}: zaczep na ramieniu musi leżeć dalej od osi niż na wsporniku")
        line = hooks(np.linspace(*WORKING, 541), spring.arm_mm, spring.bracket_mm)[1]
        reach = np.hypot(*line.T)
        low, high = result["range_mm"]
        if low > reach.min() + 5 or high < reach.max() - 5:
            notes.append(
                f"{side}: siłę zmierzono dla {low:.0f}–{high:.0f} mm, a praca wymaga {reach.min():.0f}–{reach.max():.0f} mm"
            )
        if result["r2"] < 0.99:
            notes.append(f"{side}: punkty słabo układają się w prostą, R² = {result['r2']:.3f}")
        if reach.min() <= spring.free_mm:
            notes.append(f"{side}: sprężyna będzie luźna w części zakresu barku")
        limit = values.get("dopuszczalna")
        if limit is None:
            notes.append(f"{side}: nie podano dopuszczalnej długości")
        elif reach.max() > limit[0]:
            notes.append(
                f"{side}: przy 15–150° sprężyna rozciąga się do {reach.max():.1f} mm, limit {limit[0]:g} mm"
            )
        for angle, measured in values["rozstaw"]:
            expected = float(np.hypot(*hooks(angle, spring.arm_mm, spring.bracket_mm)[1]))
            if abs(expected - measured) > CALIPER:
                notes.append(
                    f"{side}: przy {angle:g}° rozstaw {measured:g} mm, z położenia zaczepów {expected:.1f} mm"
                )
        sides[side.lower()], fits[side.lower()] = spring, result
    return SpringsConfig(**sides, measured=True), fits, notes


def section(pair):
    """Tekst sekcji springs do host/config.yaml."""
    lines = ["springs:", f"  measured: {str(pair.measured).lower()}"]
    for side in ("a", "b"):
        s = getattr(pair, side)
        lines.append(
            f"  {side}: {{free_mm: {s.free_mm:g}, force_n: {s.force_n:g}, rate_n_mm: {s.rate_n_mm:g}, "
            f"arm_mm: [{s.arm_mm[0]:g}, {s.arm_mm[1]:g}], bracket_mm: [{s.bracket_mm[0]:g}, {s.bracket_mm[1]:g}]}}"
        )
    return "\n".join(lines) + "\n"


def record(data, pair, fits, notes):
    return dict(
        springs=asdict(pair),
        dopasowanie=fits,
        punkty={side.lower(): data[side]["sila"] for side in "AB"},
        kat_zmiany_znaku_deg=turning_angle(pair),
        uwagi=notes,
    )


def load(path):
    """Wynik zapisany opcją --json, z kontrolą zgodności z punktami."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        springs = raw["springs"]
        sides = {
            s: SpringConfig(**{k: tuple(v) if isinstance(v, list) else v for k, v in springs[s].items()})
            for s in "ab"
        }
        for s, spring in sides.items():
            again = fit(raw["punkty"][s], spring.free_mm)
            if not np.allclose(
                [again["force_n"], again["rate_n_mm"]], [spring.force_n, spring.rate_n_mm], atol=1e-3
            ):
                raise ValueError(f"Sprężyna {s.upper()}: parametry nie zgadzają się z punktami pomiaru")
        return SpringsConfig(**sides, measured=True), raw
    except (KeyError, TypeError) as exc:
        raise ValueError("To nie jest wynik tools.measure_springs") from exc


def error(points, spring: SpringConfig):
    """Różnica siły zmierzonej i obliczonej z podanych parametrów [N]."""
    length, force = np.array(points, float).T
    return force - tension(length, spring.free_mm, spring.force_n, spring.rate_n_mm)


def compare(pair):
    """Różnica między sprężynami A i B w procentach średniej."""
    return {
        name: 200
        * (getattr(pair.a, name) - getattr(pair.b, name))
        / (getattr(pair.a, name) + getattr(pair.b, name))
        for name in ("free_mm", "force_n", "rate_n_mm")
        if getattr(pair.a, name) + getattr(pair.b, name)
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--json", type=Path, help="zapis wyniku dla studio3.compensation")
    args = parser.parse_args(argv)
    try:
        data = read(args.csv)
        pair, fits, notes = evaluate(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for side in "ab":
        f = fits[side]
        spread = np.sqrt(np.diag(f["covariance"]))
        print(
            f"{side.upper()}: siła początkowa {f['force_n']:.3f} ± {spread[0]:.3f} N, sztywność {f['rate_n_mm']:.4f} "
            f"± {spread[1]:.4f} N/mm, R² {f['r2']:.4f}, największy błąd {f['max_error_n']:.2f} N, n={f['points']}"
        )
    names = dict(free_mm="długość", force_n="siła początkowa", rate_n_mm="sztywność")
    print("Różnica A względem B: " + ", ".join(f"{names[k]} {v:+.1f}%" for k, v in compare(pair).items()))
    print(f"Moment pary zmienia znak przy {turning_angle(pair):.1f}°")
    for note in notes:
        print(f"UWAGA {note}")
    print("\nSekcja do host/config.yaml:\n\n" + section(pair))
    if args.json:
        args.json.write_text(
            json.dumps(record(data, pair, fits, notes), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return pair


if __name__ == "__main__":
    main()

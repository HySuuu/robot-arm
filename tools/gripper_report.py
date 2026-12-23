"""Wyniki pomiarów chwytaków i ich baza. Nie łączy się z Uno.

python -m tools.gripper_report moje_pomiary.csv --baza wyniki

Każdy zapis tworzy nową wersję, np. wyniki/jenga_v002.json. Starsze pliki pozostają bez zmian.
Arkusz: docs/pomiary_chwytaka.csv, opis: docs/59_pomiary.md.
"""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from host.config import load_config

VERSION = 1
SHEET = ["pomiar", "chwytak", "seria", "x", "y", "uwagi"]
GRIPPERS = ("jenga", "adaptacyjny")
KINDS = ("rozwarcie", "fsr", "prog", "przesuniecie", "proba", "montaz")


def read(path):
    """Punkty (seria, x, y) według chwytaka i rodzaju pomiaru. Wiersze bez y są pomijane."""
    reader = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [n.strip() for n in reader.fieldnames or []] != SHEET:
        raise ValueError(f"Pierwszy wiersz arkusza musi mieć postać {';'.join(SHEET)}")
    data = {}
    for line, row in enumerate(reader, 2):
        kind, tool, series = ((row[k] or "").strip().lower() for k in ("pomiar", "chwytak", "seria"))
        if not (row["y"] or "").strip():
            continue
        if kind not in KINDS or tool not in GRIPPERS:
            raise ValueError(f"Wiersz {line}: nieznany pomiar lub chwytak")
        try:
            x, y = (float((row[k] or "").strip().replace(",", ".")) for k in "xy")
        except ValueError:
            x = y = math.nan
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Wiersz {line}: x i y muszą być liczbami")
        if kind == "rozwarcie" and series not in ("otwieranie", "zamykanie"):
            raise ValueError(f"Wiersz {line}: seria to otwieranie albo zamykanie")
        if kind == "proba" and y not in (0, 1):
            raise ValueError(f"Wiersz {line}: wynik próby to 0 albo 1")
        data.setdefault(tool, {}).setdefault(kind, []).append((series, x, y))
    if not data:
        raise ValueError("Arkusz nie zawiera żadnego wyniku")
    return data


def statistics(values):
    v = np.asarray(values, float)
    return dict(
        n=len(v), srednia=float(v.mean()), odchylenie=float(v.std(ddof=1)) if len(v) > 1 else None,
        minimum=float(v.min()), maksimum=float(v.max()),
    )  # fmt: skip


def opening(points):
    """Tabela kąt–rozwarcie, prosta dla całości i histereza między kierunkami."""
    x, y = np.array([(x, y) for _, x, y in points]).T
    if len(np.unique(x)) < 3:
        raise ValueError("Rozwarcie: podaj co najmniej 3 różne kąty")
    slope, start = np.polyfit(x, y, 1)
    result = dict(
        mm_na_stopien=float(abs(slope)), kierunek=int(np.sign(slope)), mm_przy_90=float(start + 90 * slope),
        blad_prostej_mm=float(np.abs(y - start - slope * x).max()), n=len(x),
    )  # fmt: skip
    means = {
        way: {
            a: float(np.mean([v for s, b, v in points if s == way and b == a]))
            for s, a, _ in points
            if s == way
        }
        for way in ("otwieranie", "zamykanie")
    }
    shared = sorted(set(means["otwieranie"]) & set(means["zamykanie"]))
    if shared:
        gaps = [means["otwieranie"][a] - means["zamykanie"][a] for a in shared]
        result["histereza_mm"] = dict(
            srednia=float(np.mean(gaps)), najwieksza=float(max(gaps, key=abs)), katy=shared
        )
    result["tabela"] = means
    return result


def sensor(points):
    """Siła z odczytu FSR: F = a·(ADC / (1023 − ADC))^b, dla dzielnika z R 10 kΩ do masy."""
    force, adc = np.array([(x, y) for _, x, y in points]).T
    used = (force > 0) & (adc > 0) & (adc < 1023)
    if used.sum() < 4 or np.ptp(np.log(force[used])) < math.log(2):
        raise ValueError(
            "FSR: podaj co najmniej 4 obciążenia, największe co najmniej 2 razy większe od najmniejszego"
        )
    ratio = adc[used] / (1023 - adc[used])
    b, log_a = np.polyfit(np.log(ratio), np.log(force[used]), 1)
    if b <= 0:
        raise ValueError("FSR: odczyt powinien rosnąć z siłą")
    fitted = np.exp(log_a) * ratio**b
    error = np.abs(fitted / force[used] - 1)
    return dict(
        a_N=float(np.exp(log_a)), b=float(b), n=int(used.sum()), pominiete=int((~used).sum()),
        najwiekszy_blad=float(error.max()), zakres_N=[float(force[used].min()), float(force[used].max())],
    )  # fmt: skip


def force(profile, adc):
    """Siła [N] z odczytu ADC według profilu. Poza zmierzonym zakresem zwraca NaN."""
    adc = np.asarray(adc, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        value = profile["a_N"] * (adc / (1023 - adc)) ** profile["b"]
    low, high = profile["zakres_N"]
    return np.where((value >= low * 0.99) & (value <= high * 1.01), value, np.nan)


def wilson(k, n, z=1.959964):
    """Przedział Wilsona 95% dla k sukcesów w n próbach."""
    centre = (k + z * z / 2) / (n + z * z)
    half = z / (n + z * z) * math.sqrt(k * (n - k) / n + z * z / 4)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def success(points):
    """Skuteczność i przedział Wilsona 95%."""
    n, k = len(points), sum(y for *_, y in points)
    return dict(n=n, udane=int(k), skutecznosc=k / n, przedzial_95=wilson(k, n))


def remount(points):
    """Rozrzut położenia końcówki po ponownym montażu: odległości od średniej [mm]."""
    p = np.array([(x, y) for _, x, y in points])
    if len(p) < 3:
        raise ValueError("Montaż: podaj co najmniej 3 powtórzenia")
    distance = np.linalg.norm(p - p.mean(0), axis=1)
    return dict(
        n=len(p), najwieksze_mm=float(distance.max()), skuteczne_mm=float(np.sqrt((distance**2).mean()))
    )


def analyze(measured):
    result = {}
    for kind, points in measured.items():
        if kind in ("prog", "przesuniecie"):
            result[kind] = statistics([y for *_, y in points])
        else:
            result[kind] = dict(rozwarcie=opening, fsr=sensor, proba=success, montaz=remount)[kind](points)
    return result


def digest(record):
    body = {k: v for k, v in record.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(folder, tool, points, result, now=None):
    """Dopisuje kolejną wersję. Istniejącego pliku nie nadpisuje."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    versions = [int(p.stem.rsplit("_v", 1)[1]) for p in folder.glob(f"{tool}_v[0-9][0-9][0-9].json")]
    number = max(versions, default=0) + 1
    record = dict(
        format=VERSION, chwytak=tool, wersja=number,
        zapisano=(now or datetime.now().astimezone()).isoformat(timespec="seconds"),
        punkty={k: [list(p) for p in v] for k, v in points.items()}, wyniki=result,
    )  # fmt: skip
    record = json.loads(json.dumps(record))
    record["sha256"] = digest(record)
    path = folder / f"{tool}_v{number:03d}.json"
    with path.open("x", encoding="utf-8") as out:
        json.dump(record, out, ensure_ascii=False, indent=2)
    return path


def load(path):
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("format") != VERSION:
        raise ValueError(f"{Path(path).name}: nieobsługiwany format")
    if record.get("sha256") != digest(record):
        raise ValueError(f"{Path(path).name}: plik zmieniono po zapisie")
    return record


def latest(folder, tool):
    files = sorted(Path(folder).glob(f"{tool}_v[0-9][0-9][0-9].json"))
    return load(files[-1]) if files else None


def describe(tool, result, cfg):
    yield f"{tool}:"
    if r := result.get("rozwarcie"):
        g = cfg.gripper
        yield f"  rozwarcie {r['mm_na_stopien']:.4f} mm/°, {r['mm_przy_90']:.1f} mm przy 90°, błąd prostej do {r['blad_prostej_mm']:.2f} mm"
        if tool == "jenga":
            yield f"  w config.yaml: mm_per_deg {g.mm_per_deg:g}, w_center {g.w_center:g}, direction {g.direction}"
        if h := r.get("histereza_mm"):
            yield f"  histereza średnio {h['srednia']:+.2f} mm, najwięcej {h['najwieksza']:+.2f} mm"
    if r := result.get("fsr"):
        yield f"  FSR {r['zakres_N'][0]:g}–{r['zakres_N'][1]:g} N, największy błąd {r['najwiekszy_blad']:.0%}, pominięte {r['pominiete']}"
    for key, title, unit in (
        ("prog", "siła zatrzymania", "N"),
        ("przesuniecie", "przesunięcie klocka", "mm"),
    ):
        if r := result.get(key):
            spread = "" if r["odchylenie"] is None else f" ± {r['odchylenie']:.2f}"
            yield f"  {title} {r['srednia']:.2f}{spread} {unit}, {r['minimum']:.2f}–{r['maksimum']:.2f}, n={r['n']}"
    if r := result.get("proba"):
        low, high = r["przedzial_95"]
        yield f"  udane próby {r['udane']}/{r['n']}, przedział 95%: {low:.0%}–{high:.0%}"
    if r := result.get("montaz"):
        yield f"  ponowny montaż do {r['najwieksze_mm']:.2f} mm od średniej, n={r['n']}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--baza", type=Path, help="folder na wersjonowane wyniki")
    args = parser.parse_args(argv)
    cfg = load_config()
    try:
        data = read(args.csv)
        results = {tool: analyze(points) for tool, points in data.items()}
        for tool, result in results.items():
            print("\n".join(describe(tool, result, cfg)))
            if args.baza:
                print(f"  zapisano {save(args.baza, tool, data[tool], result)}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if all("proba" in r for r in results.values()) and len(results) == 2:
        a, b = (results[t]["proba"]["przedzial_95"] for t in GRIPPERS)
        apart = a[0] > b[1] or b[0] > a[1]
        print(
            "Różnica skuteczności chwytaków jest wyraźna."
            if apart
            else "Za mało prób, by rozróżnić skuteczność chwytaków."
        )
    return results


if __name__ == "__main__":
    main()

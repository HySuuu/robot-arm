"""Porównanie ruchu prototypu z nagrania z ruchem w modelu. Nie łączy się z Uno.

python -m tools.compare_video nagranie.mp4 ruch.csv znaczniki.json raport --plane yz

ruch.csv to eksport próbek z menu Ruch. znaczniki.json opisuje znaczniki ArUco 4×4 (słownik 50):
{"rozmiar_mm": 30, "tcp": 10, "przesuniecie_mm": [0, 0],
 "odniesienie": {"0": [-150, 20], "1": [150, 20], "2": [150, 220], "3": [-150, 220]}}
Sposób nagrania: docs/64_fizyka.md.
"""

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from tools.spring_report import write

PLANES = {"yz": ("y_mm", "z_mm"), "xz": ("x_mm", "z_mm"), "xy": ("x_mm", "y_mm")}


def markers(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        fixed = {int(k): np.array(v, float) for k, v in data["odniesienie"].items()}
        size, moving = float(data["rozmiar_mm"]), int(data["tcp"])
        offset = np.array(data.get("przesuniecie_mm", [0, 0]), float)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Niepełny opis znaczników") from exc
    points = np.array(list(fixed.values()))
    if (
        len(fixed) < 4
        or points.shape[1:] != (2,)
        or offset.shape != (2,)
        or not np.isfinite([*points.ravel(), *offset]).all()
    ):
        raise ValueError("Podaj co najmniej 4 znaczniki odniesienia z dwiema współrzędnymi")
    if moving in fixed or not 0 < size <= 1000 or not all(0 <= i < 50 for i in (*fixed, moving)):
        raise ValueError("Numery 0–49, znacznik TCP inny niż znaczniki odniesienia")
    centred = points - points.mean(0)
    if np.linalg.svd(centred, compute_uv=False)[1] < size:
        raise ValueError("Znaczniki odniesienia nie mogą leżeć na jednej prostej")
    return fixed, moving, offset


def track(path, fixed, moving, offset=(0, 0)):
    """Tor znacznika w płaszczyźnie odniesienia: czas [s], położenie [mm] i liczba klatek."""
    import cv2

    video = cv2.VideoCapture(str(path))
    if not video.isOpened():
        raise ValueError(f"Nie można otworzyć nagrania {path}")
    settings = cv2.aruco.DetectorParameters()
    settings.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), settings)
    fps = video.get(cv2.CAP_PROP_FPS)
    found, count, previous = [], 0, -1.0
    try:
        while True:
            ok, frame = video.read()
            if not ok:
                break
            # Telefony zapisują zmienną liczbę klatek, dlatego pierwszeństwo ma czas klatki.
            clock = video.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if clock <= previous:
                clock = count / fps if fps > 0 else math.nan
            if not math.isfinite(clock) or clock <= previous:
                raise ValueError("Nagranie nie ma poprawnego czasu klatek")
            previous = clock
            count += 1
            corners, ids, _ = detector.detectMarkers(frame)
            seen = (
                {} if ids is None else {int(i): c.reshape(4, 2).mean(0) for i, c in zip(ids.ravel(), corners)}
            )
            known = [i for i in fixed if i in seen]
            if moving not in seen or len(known) < 4:
                continue
            matrix, _ = cv2.findHomography(
                np.array([seen[i] for i in known]), np.array([fixed[i] for i in known])
            )
            if matrix is None:
                continue
            place = matrix @ [*seen[moving], 1]
            found.append((clock, *(place[:2] / place[2] + offset)))
    finally:
        video.release()
    if len(found) < 10:
        raise ValueError(f"Znaczniki widoczne razem tylko w {len(found)} z {count} klatek")
    data = np.array(found)
    return data[:, 0], data[:, 1:], count


def read_motion(path, plane):
    table = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    names = ("t_s", *PLANES[plane])
    if not set(names) <= set(table.fieldnames or []):
        raise ValueError(f"Plik ruchu musi mieć kolumny {', '.join(names)}")
    data = np.array([[float(row[n]) for n in names] for row in table])
    if len(data) < 2 or not np.isfinite(data).all() or not np.all(np.diff(data[:, 0]) > 0):
        raise ValueError("Czas w pliku ruchu musi rosnąć")
    return data[:, 0], data[:, 1:]


def compare(times, path, model_times, model):
    """Przesunięcie czasu o najmniejszym błędzie i odchyłki od modelu [mm]."""

    def expected(shift):
        return np.column_stack([np.interp(times - shift, model_times, column) for column in model.T])

    def error(shift):
        return float(np.sqrt(np.mean(np.sum((path - expected(shift)) ** 2, axis=1))))

    low, high = times[0] - model_times[-1], times[-1] - model_times[0]
    step = min(0.02, (high - low) / 200)
    grid = np.arange(low, high + step, step)
    best = float(grid[int(np.argmin([error(s) for s in grid]))])
    while step > 1e-4:
        step /= 2
        best = min((best - step, best, best + step), key=error)
    gaps = np.linalg.norm(path - expected(best), axis=1)
    return best, expected(best), gaps


def report(video, motion, layout, folder, plane="yz"):
    fixed, moving, offset = markers(layout)
    times, path, count = track(video, fixed, moving, offset)
    model_times, model = read_motion(motion, plane)
    shift, expected, gaps = compare(times, path, model_times, model)
    active = (times >= shift + model_times[0]) & (times <= shift + model_times[-1])
    if active.sum() < 5:
        raise ValueError("Nagranie nie obejmuje ruchu z modelu")
    length = float(np.linalg.norm(np.diff(model, axis=0), axis=1).sum())
    result = dict(
        klatki=count,
        zmierzone=len(times),
        w_ruchu=int(active.sum()),
        poczatek_s=shift,
        droga_mm=length,
        rmse_mm=float(np.sqrt(np.mean(gaps[active] ** 2))),
        p95_mm=float(np.percentile(gaps[active], 95)),
        maksimum_mm=float(gaps[active].max()),
        koniec_mm=float(np.median(gaps[times > shift + model_times[-1]]))
        if (times > shift + model_times[-1]).any()
        else None,
    )
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    axes = [name[0] for name in PLANES[plane]]
    write(
        folder / "porownanie.csv",
        [
            "t_s",
            *[f"{a}_nagranie_mm" for a in axes],
            *[f"{a}_model_mm" for a in axes],
            "roznica_mm",
            "w_ruchu",
        ],
        [
            [float(t), *map(float, p), *map(float, e), float(g), int(a)]
            for t, p, e, g, a in zip(times, path, expected, gaps, active)
        ],
    )
    end = "–" if result["koniec_mm"] is None else f"{result['koniec_mm']:.2f} mm"
    lines = [
        "# Porównanie modelu z nagraniem",
        "",
        f"Płaszczyzna {plane.upper()}, znaczniki widoczne w {len(times)} z {count} klatek.",
        "",
        "| Wielkość | Wynik |",
        "| --- | ---: |",
        f"| Droga w modelu | {length:.1f} mm |",
        f"| Błąd średniokwadratowy | {result['rmse_mm']:.2f} mm |",
        f"| 95. percentyl | {result['p95_mm']:.2f} mm |",
        f"| Największa różnica | {result['maksimum_mm']:.2f} mm |",
        f"| Różnica po ruchu | {end} |",
        "",
        f"Początek ruchu w nagraniu dopasowano na {shift:.3f} s. Stałe opóźnienie startu jest przez to pominięte.",
        "",
        "Plik porownanie.csv: separator to średnik, znak dziesiętny to kropka.",
    ]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("markers", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--plane", choices=PLANES, default="yz")
    args = parser.parse_args(argv)
    try:
        result = report(args.video, args.motion, args.markers, args.folder, args.plane)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Błąd średniokwadratowy {result['rmse_mm']:.2f} mm. Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

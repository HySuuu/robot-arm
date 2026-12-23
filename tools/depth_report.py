"""Porównanie RGB i RGB-D na zapisanych klatkach ze znaną prawdą.

python -m tools.depth_report example FOLDER          zapis rysowanej sceny z prawdą
python -m tools.depth_report compare FOLDER RAPORT   raport z folderu zawierającego prawda.csv
python -m tools.depth_report scene FOLDER scena.json przeszkody z ostatniej klatki dla Studio
"""

import argparse
from collections import deque
import csv
from dataclasses import dataclass
import math
from pathlib import Path

import cv2
import numpy as np

from host.simulation.workbench import SHAPES, scene_json
from host.vision.outlines import survey
from studio3 import cloud
from studio3.depth import LIMIT_MS, Recording, save
from studio3.watch import locate
from tools import depth_scene

TRUTH = "prawda.csv"
HEAD = ("czas_s", "rodzaj", "x_mm", "y_mm", "gora_mm", "dlugosc_mm", "szerokosc_mm", "kat_deg")
METHODS = ("RGB, blat", "RGB, 15 mm", "RGB-D", "sama głębia")
NEAR_MM = 40.0
BLOCK, OTHER = "klocek", "przeszkoda"


@dataclass
class Item:
    kind: str
    x: float
    y: float
    top: float | None
    yaw: float
    length: float = 75.0
    width: float = 25.0


def example(folder, count=6):
    """Kolor i głębia 30 Hz z odstępem 6 ms. Dodatkowa głębia w środku przerwy musi zostać pominięta."""
    rig, pose = depth_scene.rig(), depth_scene.look_down(tilt=(3, -2))
    colors, depths, rows = [], [], []
    for n, objects in enumerate(depth_scene.example(count)):
        color, depth = depth_scene.shoot(rig, pose, objects, seed=n)
        time = 1 + n / 10
        colors.append((time, color))
        depths += [(time + 0.006, depth), (time + 0.05, depth)]
        for o in objects:
            covered = any((p.x, p.y) == (o.x, o.y) and p.z > o.z for p in objects)
            if not covered:
                kind = BLOCK if o.kind == SHAPES[2] else OTHER
                rows.append((f"{time:.6f}", kind, o.x, o.y, o.z + o.height, o.length, o.width, o.yaw % 180))
    save(folder, rig, colors, depths)
    with open(Path(folder) / TRUTH, "w", encoding="utf-8", newline="") as file:
        csv.writer(file, delimiter=";").writerows([HEAD, *rows])


def truth(path):
    found = {}
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        if tuple(reader.fieldnames or ()) != HEAD:
            raise ValueError(f"{path.name}: wymagane kolumny {';'.join(HEAD)}.")
        for number, row in enumerate(reader, 2):
            try:
                time, x, y, top, length, width, yaw = (
                    float((row[k] or "").replace(",", ".")) for k in HEAD if k != "rodzaj"
                )
            except ValueError as exc:
                raise ValueError(f"{path.name}, wiersz {number}: wymagane liczby.") from exc
            if (
                row["rodzaj"] not in (BLOCK, OTHER)
                or not np.isfinite([time, x, y, top, length, width, yaw]).all()
            ):
                raise ValueError(f"{path.name}, wiersz {number}: rodzaj to {BLOCK} albo {OTHER}.")
            found.setdefault(round(time, 6), []).append(Item(row["rodzaj"], x, y, top, yaw, length, width))
    return found


def lift(item, eye, height):
    """Punkt widziany na blacie w (x, y) przesunięty wzdłuż promienia na podaną wysokość."""
    share = height / eye[2]
    x, y = np.array([item.x, item.y]) * (1 - share) + eye[:2] * share
    return Item(item.kind, float(x), float(y), height, item.yaw)


def measure(frame):
    """Wykrycia każdą metodą. Położenie kamery wyznaczają znaczniki."""
    pose = cloud.camera_pose(frame)
    eye = pose[:3, 3]
    sensor = frame.rig.color
    flat = cv2.undistort(frame.color, sensor.matrix, sensor.distortion)
    faces = [Item(BLOCK, f.x, f.y, None, f.yaw) for f in survey(flat, locate(flat), wide=True)[0]]
    scene = cloud.read(frame, pose)

    mask, _ = cloud.reliable(frame.depth)
    points = scene.table.level(cloud.robot_points(frame, pose, mask))
    shadow = points[:, :2] + (points[:, :2] - eye[:2]) * (points[:, 2] / (eye[2] - points[:, 2]))[:, None]
    joined = []
    for face in faces:
        near = np.hypot(*(shadow - (face.x, face.y)).T) < 8
        if near.sum() >= 5:
            joined.append(lift(face, eye, float(np.median(points[near, 2]))))
    # Sama głębia nie rozróżnia klocka i przeszkody.
    alone = [Item("", o.x, o.y, o.height, o.yaw, o.length, o.width) for o in scene.raw]
    return dict(zip(METHODS, (faces, [lift(f, eye, 15.0) for f in faces], joined, alone))), scene


def match(expected, found):
    """Najbliższe pary do 40 mm, każde wykrycie raz."""
    pairs, left = [], list(range(len(found)))
    order = sorted(
        (math.hypot(e.x - f.x, e.y - f.y), i, j) for i, e in enumerate(expected) for j, f in enumerate(found)
    )
    used = set()
    for far, i, j in order:
        if far <= NEAR_MM and i not in used and j in left:
            pairs.append((expected[i], found[j]))
            used.add(i)
            left.remove(j)
    return pairs, len(left)


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else None


def score(frames, method, kind, tops=None):
    """Wynik metody dla przedmiotów rodzaju kind, opcjonalnie o podanej wysokości góry."""
    pairs, count, extra = [], 0, 0
    for expected, results in frames:
        chosen, rest = match(expected, results[method])
        extra += rest
        count += sum(e.kind == kind and (tops is None or e.top == tops) for e in expected)
        pairs += [(e, f) for e, f in chosen if e.kind == kind and (tops is None or e.top == tops)]
    return dict(
        prawda=count,
        wykryte=len(pairs),
        nadmiar=extra,
        xy=rms([math.hypot(e.x - f.x, e.y - f.y) for e, f in pairs]),
        kat=rms([(e.yaw - f.yaw + 90) % 180 - 90 for e, f in pairs]),
        wysokosc=rms([e.top - f.top for e, f in pairs if f.top is not None]),
    )


def number(value, digits=1):
    return "–" if value is None else f"{value:.{digits}f}".replace(".", ",")


def compare(folder, target, limit_ms=LIMIT_MS):
    record, expected = Recording(folder, limit_ms), truth(Path(folder) / TRUTH)
    frames, gaps, notes, detail = [], [], [], []
    for frame in record:
        items = expected.pop(round(frame.color_time, 6), None)
        if items is None:
            continue
        results, scene = measure(frame)
        frames.append((items, results))
        gaps.append(frame.gap_ms)
        notes += [f"{frame.color_time:.3f} s: {text}" for text in scene.warnings()]
        for method in METHODS:
            for e, f in match(items, results[method])[0]:
                height = "" if f.top is None or method == METHODS[1] else f"{f.top - e.top:.2f}"
                detail.append(
                    (
                        f"{frame.color_time:.6f}",
                        method,
                        e.kind,
                        e.x,
                        e.y,
                        e.top,
                        f"{f.x - e.x:.2f}",
                        f"{f.y - e.y:.2f}",
                        height,
                    )
                )
    if not frames:
        raise ValueError("Żadna klatka nie ma opisu w prawda.csv.")
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    lines = [
        "# RGB i RGB-D na wspólnym zbiorze",
        "",
        f"Klatki: {len(frames)}. Różnica czasu obrazu i głębi do {number(max(gaps))} ms przy limicie {number(limit_ms)} ms.",
        f"Bez pary pominięto {record.dropped['color']} obrazów i {record.dropped['depth']} map głębi. "
        f"Opisane klatki bez pary: {len(expected)}.",
        "",
        "## Klocki",
        "",
        "Błąd to RMSE środka górnej powierzchni. RGB, 15 mm zakłada jedną warstwę na blacie.",
        "",
        "| Metoda | Wykryte | XY [mm] | Kąt [°] | Wysokość [mm] |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for method in METHODS:
        s = score(frames, method, BLOCK)
        height = None if method == METHODS[1] else s["wysokosc"]
        lines.append(
            f"| {method} | {s['wykryte']}/{s['prawda']} | {number(s['xy'])} | {number(s['kat'])} | {number(height)} |"
        )
    tops = sorted({e.top for items, _ in frames for e in items if e.kind == BLOCK})
    lines += ["", "## Błąd XY według wysokości góry klocka [mm]", ""]
    lines += ["| Metoda | " + " | ".join(f"{t:g} mm" for t in tops) + " |", "| --- |" + " ---: |" * len(tops)]
    for method in METHODS:
        values = [number(score(frames, method, BLOCK, t)["xy"]) for t in tops]
        lines.append(f"| {method} | " + " | ".join(values) + " |")
    lines += [
        "",
        "## Inne przeszkody",
        "",
        "| Metoda | Wykryte | XY [mm] | Wysokość [mm] |",
        "| --- | ---: | ---: | ---: |",
    ]
    for method in (METHODS[0], METHODS[3]):
        s = score(frames, method, OTHER)
        lines.append(
            f"| {method} | {s['wykryte']}/{s['prawda']} | {number(s['xy'])} | {number(s['wysokosc'])} |"
        )
    extra = {m: score(frames, m, BLOCK)["nadmiar"] for m in METHODS}
    lines += ["", "Wykrycia bez odpowiednika: " + ", ".join(f"{m} {n}" for m, n in extra.items()) + "."]
    if notes:
        lines += ["", "## Ostrzeżenia", "", *(f"- {n}" for n in notes)]
    (target / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(target / "bledy.csv", "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(("czas_s", "metoda", "rodzaj", "x_mm", "y_mm", "gora_mm", "dx_mm", "dy_mm", "dz_mm"))
        writer.writerows(detail)
    return frames


def scene(folder, target, limit_ms=LIMIT_MS):
    """Przeszkody z ostatniej klatki w pliku sceny, który otwiera Studio."""
    target = Path(target)
    if target.exists():
        raise ValueError("Plik już istnieje. Podaj nową nazwę.")
    last = deque(Recording(folder, limit_ms), maxlen=1)
    if not last:
        raise ValueError("Brak obrazu i głębi z tego samego czasu.")
    result = cloud.read(last[0])
    target.write_text(scene_json(result.obstacles), encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=("example", "compare", "scene"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("target", type=Path, nargs="?")
    parser.add_argument("--limit-ms", type=float, default=LIMIT_MS, help="dopuszczalna różnica czasu")
    args = parser.parse_args(argv)
    if args.command != "example" and args.target is None:
        parser.error("Podaj miejsce zapisu wyniku.")
    try:
        if args.command == "example":
            example(args.folder)
            print(f"Zapisano rysowaną scenę w {args.folder}")
        elif args.command == "compare":
            compare(args.folder, args.target, args.limit_ms)
            print(f"Zapisano {args.target / 'raport.md'}")
        else:
            result = scene(args.folder, args.target, args.limit_ms)
            print(f"Przeszkody: {len(result.obstacles)} • zapisano {args.target}")
            for text in result.warnings():
                print(text)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

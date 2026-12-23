"""Zbiór oznaczonych zdjęć klocków: odczyt z CVAT i Label Studio, kontrola i podział według sesji.

python -m tools.detection_data check zbior.csv oznaczenia.xml
python -m tools.detection_data split zbior.csv podzial.json --test 0.3 --seed 1

Kolumny zbior.csv i nazwy etykiet opisuje docs/66_detekcja_klockow.md.
"""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import random
import xml.etree.ElementTree as ET

import cv2
import numpy as np

from host.vision.sorting import COLORS, SHAPES_2D
from studio3.vision import image_file

BLOCK = "klocek"
LABELS = {BLOCK} | {f"{color} {shape}" for color in COLORS for shape in SHAPES_2D}
MODES = {"klocki", "figury"}
FIELDS = ["zdjecie", "sesja", "scena", "swiatlo", "tryb", "profil"]
SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}
TEST, TUNE = "test", "strojenie"


@dataclass(frozen=True)
class Mark:
    """Obrys przedmiotu w pikselach oryginalnego zdjęcia."""

    label: str
    points: np.ndarray = field(compare=False)
    hidden: bool = False


@dataclass(frozen=True)
class Photo:
    path: Path
    session: str
    scene: str
    light: str
    mode: str
    profile: Path | None

    @property
    def name(self):
        return self.path.name


def turned(corner, width, height, degrees, pivot):
    """Obrócony prostokąt. Dodatni kąt obraca zgodnie z ruchem wskazówek zegara, jak w edytorach."""
    x, y = corner
    points = np.array([[x, y], [x + width, y], [x + width, y + height], [x, y + height]], float) - pivot
    a = math.radians(degrees)
    return points @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + pivot


def outline(node):
    if node.tag == "polygon":
        return np.array([[float(v) for v in p.split(",")] for p in node.get("points").split(";")])
    x0, y0, x1, y1 = (float(node.get(k)) for k in ("xtl", "ytl", "xbr", "ybr"))
    return turned(
        (x0, y0), x1 - x0, y1 - y0, float(node.get("rotation", 0)), np.array([x0 + x1, y0 + y1]) / 2
    )


def tree(path):
    raw = Path(path).read_bytes()
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Plik XML zawiera definicje, których CVAT nie zapisuje")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Uszkodzony plik XML: {exc}") from None


def cvat(path):
    """CVAT for images 1.1: nazwa zdjęcia i jego obrysy."""
    found = {}
    for image in tree(path).iter("image"):
        nodes = [n for n in image if n.tag in ("box", "polygon")]
        marks = [Mark(n.get("label").strip().lower(), outline(n), n.get("occluded") == "1") for n in nodes]
        found[Path(image.get("name")).name] = marks
    if not found:
        raise ValueError("Brak zdjęć. Wybierz w CVAT eksport „CVAT for images 1.1”")
    return found


def cvat_video(path):
    """CVAT for video 1.1: dla każdej klatki numer przedmiotu i jego obrys."""
    frames = {}
    for track in tree(path).iter("track"):
        for node in track:
            if node.tag in ("box", "polygon") and node.get("outside") != "1":
                mark = Mark(track.get("label").strip().lower(), outline(node), node.get("occluded") == "1")
                frames.setdefault(int(node.get("frame")), {})[int(track.get("id"))] = mark
    if not frames:
        raise ValueError("Brak torów. Wybierz w CVAT eksport „CVAT for video 1.1”")
    return frames


def label_studio(path):
    """Eksport JSON z Label Studio. Współrzędne są tam w procentach obrazu."""
    found = {}
    for task in json.loads(Path(path).read_text(encoding="utf-8")):
        done = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(done) > 1:
            raise ValueError(f"Zadanie {task.get('id')} ma kilka oznaczeń. Zostaw jedno")
        source = next(v for v in task["data"].values() if Path(str(v)).suffix.lower() in SUFFIXES)
        if not done:
            continue
        marks = []
        for item in done[0]["result"]:
            v, size = (
                item.get("value", {}),
                np.array([item.get("original_width", 0), item.get("original_height", 0)]),
            )
            if item.get("type") == "polygonlabels":
                points, names = np.array(v["points"], float) / 100 * size, v["polygonlabels"]
            elif item.get("type") == "rectanglelabels":
                corner = np.array([v["x"], v["y"]]) / 100 * size
                width, height = np.array([v["width"], v["height"]]) / 100 * size
                points, names = (
                    turned(corner, width, height, v.get("rotation", 0), corner),
                    v["rectanglelabels"],
                )
            else:
                continue
            marks.append(Mark(names[0].strip().lower(), points))
        found[Path(str(source)).name] = marks
    if not found:
        raise ValueError("Brak ukończonych oznaczeń")
    return found


def marks(path, photos):
    """Obrysy przypisane do zdjęć z arkusza. Label Studio dopisuje przed nazwą własny skrót."""
    found = label_studio(path) if Path(path).suffix.lower() == ".json" else cvat(path)
    result = {}
    for photo in photos:
        names = [n for n in found if n == photo.name or n.partition("-")[2] == photo.name]
        if len(names) > 1:
            raise ValueError(f"{photo.name}: kilka pasujących zdjęć w oznaczeniach")
        if names:
            result[photo.name] = found.pop(names[0])
    return result, sorted(found)


def sheet(path):
    path, photos = Path(path), []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        if reader.fieldnames != FIELDS:
            raise ValueError("Kolumny: " + ", ".join(FIELDS))
        for number, row in enumerate(reader, 2):
            row = {k: (v or "").strip() for k, v in row.items() if k}
            if not any(row.values()):
                continue
            if not row["zdjecie"] or not row["sesja"] or not row["swiatlo"]:
                raise ValueError(f"Wiersz {number}: podaj zdjęcie, sesję i światło")
            mode = row["tryb"] or "klocki"
            if mode not in MODES:
                raise ValueError(f"Wiersz {number}: tryb to klocki albo figury")
            profile = path.parent / row["profil"] if row["profil"] else None
            photos.append(
                Photo(path.parent / row["zdjecie"], row["sesja"], row["scena"], row["swiatlo"], mode, profile)
            )
    if not photos:
        raise ValueError("Arkusz nie ma zdjęć")
    repeated = [name for name, n in Counter(p.name for p in photos).items() if n > 1]
    if repeated:
        raise ValueError(f"Powtórzone nazwy zdjęć: {', '.join(repeated)}")
    return photos


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(photos, found, extra=()):
    """Lista błędów zbioru. Pusta lista oznacza zbiór gotowy do użycia."""
    problems = [f"{name}: oznaczone, ale brak w arkuszu" for name in extra]
    owners = {}
    for photo in photos:
        if not photo.path.is_file():
            problems.append(f"{photo.name}: brak pliku")
            continue
        if photo.profile and not photo.profile.is_file():
            problems.append(f"{photo.name}: brak profilu {photo.profile.name}")
        mark = digest(photo.path)
        if mark in owners:
            problems.append(f"{photo.name}: kopia zdjęcia {owners[mark]}")
        owners.setdefault(mark, photo.name)
        if photo.name not in found:
            problems.append(f"{photo.name}: brak oznaczeń")
            continue
        height, width = image_file(photo.path).shape[:2]
        shapes = []
        for number, m in enumerate(found[photo.name], 1):
            place = f"{photo.name}, obrys {number}"
            if m.label not in LABELS:
                problems.append(f"{place}: nieznana etykieta „{m.label}”")
            elif (m.label == BLOCK) != (photo.mode == "klocki"):
                problems.append(f"{place}: etykieta „{m.label}” nie pasuje do trybu {photo.mode}")
            points = np.float32(m.points)
            if points.shape[0] < 3 or not np.isfinite(points).all() or cv2.contourArea(points) < 25:
                problems.append(f"{place}: obrys bez powierzchni")
                continue
            if points.min() < -2 or (points.max(axis=0) > (width + 2, height + 2)).any():
                problems.append(f"{place}: poza zdjęciem")
            hull = cv2.convexHull(points)
            for other, old in enumerate(shapes, 1):
                shared = cv2.intersectConvexConvex(hull, old)[0]
                if shared > 0.7 * min(cv2.contourArea(hull), cv2.contourArea(old)):
                    problems.append(f"{place}: pokrywa się z obrysem {other}")
            shapes.append(hull)
    return problems


def split(photos, share=0.3, seed=0, previous=None):
    """Całe sesje trafiają do jednego zbioru. Wcześniejszy podział zostaje bez zmian."""
    if not 0 < share < 1:
        raise ValueError("Udział testu ma być między 0 a 1")
    counts = Counter(p.session for p in photos)
    if len(counts) < 2:
        raise ValueError("Potrzeba zdjęć z co najmniej 2 sesji")
    chosen = dict((previous or {}).get("sesje", {}))
    fresh = sorted(set(counts) - set(chosen))
    random.Random(seed).shuffle(fresh)
    test = sum(counts[s] for s, name in chosen.items() if name == TEST)
    for session in fresh:
        missing = share * len(photos) - test
        # Sesja trafia do testu, gdy przybliża go do żądanego udziału.
        chosen[session] = TEST if abs(missing - counts[session]) < abs(missing) else TUNE
        test += counts[session] * (chosen[session] == TEST)
    for name in (TEST, TUNE):
        if fresh and name not in {chosen[s] for s in counts}:
            smallest = min(fresh, key=counts.get)
            chosen[smallest] = name
    if {chosen[s] for s in counts} != {TEST, TUNE}:
        raise ValueError("Jeden ze zbiorów jest pusty. Dodaj sesję")
    hashes = {p.name: digest(p.path) for p in photos}
    sides = {}
    for p in photos:
        other = sides.setdefault(hashes[p.name], (chosen[p.session], p.name))
        if other[0] != chosen[p.session]:
            raise ValueError(f"To samo zdjęcie w obu zbiorach: {other[1]} i {p.name}")
    return dict(wersja=1, ziarno=seed, udzial=share, sesje=dict(sorted(chosen.items())), zdjecia=hashes)


def chosen(photos, division, name):
    """Zdjęcia zbioru name. Podmienione zdjęcie albo nieprzypisana sesja przerywa ocenę."""
    for p in photos:
        if p.session not in division["sesje"] or p.name not in division["zdjecia"]:
            raise ValueError(f"{p.name}: brak w podziale. Uruchom split ponownie")
        if division["zdjecia"][p.name] != digest(p.path):
            raise ValueError(f"{p.name}: zdjęcie zmieniono po podziale")
    return [p for p in photos if division["sesje"][p.session] == name]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("check", help="kontrola arkusza, zdjęć i oznaczeń")
    one.add_argument("sheet", type=Path)
    one.add_argument("marks", type=Path)
    two = commands.add_parser("split", help="podział na strojenie i test według sesji")
    two.add_argument("sheet", type=Path)
    two.add_argument("out", type=Path)
    two.add_argument("--test", type=float, default=0.3)
    two.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        photos = sheet(args.sheet)
        if args.command == "check":
            found, extra = marks(args.marks, photos)
            problems = check(photos, found, extra)
            for text in problems:
                print(text)
            total = Counter(m.label for items in found.values() for m in items)
            print(f"{len(photos)} zdjęć, {len({p.session for p in photos})} sesji, błędy: {len(problems)}")
            print(", ".join(f"{label}: {n}" for label, n in sorted(total.items())) or "Brak obrysów")
            return int(bool(problems))
        previous = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else None
        division = split(photos, args.test, args.seed, previous)
        args.out.write_text(json.dumps(division, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sides = Counter(division["sesje"][p.session] for p in photos)
        print(f"Strojenie: {sides[TUNE]} zdjęć, test: {sides[TEST]} zdjęć")
    except (OSError, KeyError, TypeError, AttributeError, StopIteration, ValueError) as exc:
        parser.error(str(exc) or type(exc).__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

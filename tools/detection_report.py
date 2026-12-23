"""Ocena detekcji klocków na oznaczonych zdjęciach i nagraniach. Nie łączy się z Uno.

python -m tools.detection_report photos zbior.csv oznaczenia.xml podzial.json raport
python -m tools.detection_report video nagranie.mp4 tory.xml raport --profile mata.json

Sposób przygotowania danych: docs/66_detekcja_klockow.md.
"""

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np

from host.vision.outlines import survey
from host.vision.sorting import scan
from studio3.vision import Profile, Tracker, image_file
from studio3.watch import FIELD, locate
from tools.detection_data import BLOCK, TEST, TUNE, chosen, cvat_video, marks, sheet
from tools.gripper_report import wilson
from tools.spring_report import write

MATCH = 0.5  # najmniejszy wspólny udział pola (IoU)
BASE = "równe"  # światło, z którym porównywane są pozostałe
LEVELS = (0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
BRIGHT = 250  # od tej jasności kanału piksel jest prześwietlony


class Found:
    """Wykryty przedmiot [mm]. confidence nie dotyczy figur, bo scan sprawdza je bez punktacji."""

    def __init__(self, label, x, y, length, width, yaw, confidence=1.0, item=None):
        self.label, self.x, self.y, self.yaw, self.confidence, self.item = label, x, y, yaw, confidence, item
        self.round = label.endswith("koło")
        self.square = label.endswith("kwadrat")
        if self.round:
            a = np.linspace(0, 2 * math.pi, 24, endpoint=False)
            self.points = np.float32(np.c_[x + length / 2 * np.cos(a), y + length / 2 * np.sin(a)])
        else:
            self.points = cv2.boxPoints(((x, y), (length, width), yaw))


def mapping(profile, image):
    """Obraz po korekcji, narożniki maty i przeliczenie pikseli zdjęcia na mm."""
    corrected = profile.correct(image)
    wide = not profile.corners
    corners = locate(corrected) if wide else profile.corners
    matrix = cv2.getPerspectiveTransform(np.float32(corners), FIELD)

    def to_mm(points):
        points = np.asarray(points, float).reshape(-1, 1, 2)
        if profile.matrix is not None:
            lens = np.asarray(profile.matrix, float)
            points = cv2.undistortPoints(points, lens, np.asarray(profile.distortion, float), P=lens)
        return cv2.perspectiveTransform(points, matrix)[:, 0]

    return corrected, corners, wide, to_mm


def detect(corrected, corners, wide, mode):
    """Wykryte przedmioty, niepewne miejsca i obraz maty. None zamiast miejsc odrzuca cały obraz."""
    if mode == "figury":
        try:
            items, mat = scan(corrected, corners, annotate=False, wide=wide)
        except ValueError:
            return [], None, None
        return (
            [Found(f"{i.color} {i.shape}", i.x, i.y, i.length, i.width, i.yaw, item=i) for i in items],
            [],
            mat,
        )
    from host.simulation.tower import Block

    faces, doubts, mat = survey(corrected, corners, wide=wide)
    found = [
        Found(BLOCK, f.x, f.y, 75, 25, f.yaw, f.confidence, Block(f.x, f.y, f.yaw).obstacle()) for f in faces
    ]
    return found, doubts, mat


def overlap(a, b):
    a, b = cv2.convexHull(np.float32(a)), cv2.convexHull(np.float32(b))
    shared = cv2.intersectConvexConvex(a, b)[0]
    return shared / max(1e-9, cv2.contourArea(a) + cv2.contourArea(b) - shared)


def pairs(truth, found):
    """Pary prawda–wykrycie z tą samą etykietą, od największego wspólnego pola."""
    options = [
        (overlap(points, f.points), i, j)
        for i, (label, points) in enumerate(truth)
        for j, f in enumerate(found)
        if label == f.label
    ]
    result = {}
    for value, i, j in sorted(options, reverse=True):
        if value >= MATCH and i not in result and j not in result.values():
            result[i] = j
    return result


def errors(points, f):
    """Błąd środka [mm] i kąta [°]. Kąt koła nie ma znaczenia."""
    (x, y), (w, h), angle = cv2.minAreaRect(np.float32(points))
    if f.round:
        return math.hypot(f.x - x, f.y - y), None
    period = 90 if f.square else 180
    yaw = angle if w >= h else angle + 90
    return math.hypot(f.x - x, f.y - y), abs((f.yaw - yaw + period / 2) % period - period / 2)


def examine(photo, items):
    """Wynik jednego zdjęcia: trafienia, fałszywe wykrycia, odrzucone i pominięte klocki."""
    image = image_file(photo.path)
    data = json.loads(photo.profile.read_text(encoding="utf-8")) if photo.profile else {}
    profile = Profile(**data) if data else Profile(image.shape[1::-1], [])
    corrected, corners, wide, to_mm = mapping(profile, image)
    found, doubts, mat = detect(corrected, corners, wide, photo.mode)
    truth = [(m.label, to_mm(m.points)) for m in items]
    matched = pairs(truth, found)
    rejected = 0
    for i, (_, points) in enumerate(truth):
        if i in matched:
            continue
        center = tuple(map(float, np.mean(points, axis=0)))
        areas = [cv2.boxPoints(((d.x, d.y), (d.length, d.width), d.yaw)) for d in doubts or ()]
        rejected += doubts is None or any(cv2.pointPolygonTest(a, center, False) >= 0 for a in areas)
    measured = [errors(truth[i][1], found[j]) for i, j in matched.items()]
    return dict(
        photo=photo,
        truth=len(truth),
        hits=len(matched),
        false=len(found) - len(matched),
        rejected=int(rejected),
        silent=len(truth) - len(matched) - int(rejected),
        hit_confidence=[found[j].confidence for j in matched.values()],
        false_confidence=[f.confidence for j, f in enumerate(found) if j not in matched.values()],
        shift=[mm for mm, _ in measured],
        turn=[deg for _, deg in measured if deg is not None],
        bright=float((mat.max(axis=2) >= BRIGHT).mean()) if mat is not None else None,
    )


def ratio(a, b):
    return a / b if b else None


def f1(hits, false, truth):
    return ratio(2 * hits, truth + hits + false)


def total(rows):
    n = {k: sum(r[k] for r in rows) for k in ("truth", "hits", "false", "rejected", "silent")}
    shift = [v for r in rows for v in r["shift"]]
    turn = [v for r in rows for v in r["turn"]]
    seen = n["hits"] + n["false"]
    return dict(
        zdjecia=len(rows),
        klocki=n["truth"],
        trafione=n["hits"],
        falszywe=n["false"],
        odrzucone=n["rejected"],
        pominiete=n["silent"],
        precision=ratio(n["hits"], seen),
        precision_95=wilson(n["hits"], seen) if seen else None,
        recall=ratio(n["hits"], n["truth"]),
        recall_95=wilson(n["hits"], n["truth"]) if n["truth"] else None,
        f1=f1(n["hits"], n["false"], n["truth"]),
        blad_mm=float(np.median(shift)) if shift else None,
        blad_mm_p95=float(np.percentile(shift, 95)) if shift else None,
        blad_stopnie_p95=float(np.percentile(turn, 95)) if turn else None,
    )


def levels(rows):
    """Precision, recall i F1 po odrzuceniu wykryć poniżej progu pewności."""
    truth = sum(r["truth"] for r in rows)
    result = []
    for level in LEVELS:
        hits = sum(c >= level for r in rows for c in r["hit_confidence"])
        false = sum(c >= level for r in rows for c in r["false_confidence"])
        result.append(
            (level, hits, false, ratio(hits, hits + false), ratio(hits, truth), f1(hits, false, truth))
        )
    return result


def lights(rows):
    """Porównanie oświetlenia z równym światłem. Przy opisanych scenach używa tylko wspólnych."""
    groups = {}
    for r in rows:
        groups.setdefault(r["photo"].light.lower(), []).append(r)
    base = groups.pop(BASE, None)
    result = [(BASE, total(base), None, base)] if base else []
    for name, group in sorted(groups.items()):
        paired = None
        if base:
            shared = {r["photo"].scene for r in base} & {r["photo"].scene for r in group} - {""}
            if shared:
                now, then = (total([r for r in g if r["photo"].scene in shared]) for g in (group, base))
                paired = dict(
                    sceny=len(shared),
                    **{
                        k: None if now[k] is None or then[k] is None else now[k] - then[k]
                        for k in ("f1", "blad_mm")
                    },
                )
        result.append((name, total(group), paired, group))
    return result


def number(value, digits=2, sign=False):
    return "–" if value is None else f"{value:{'+' if sign else ''}.{digits}f}"


def span(value, limits):
    return "–" if value is None else f"{value:.2f} ({limits[0]:.2f}–{limits[1]:.2f})"


def report(folder, rows, name):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    t = total(rows)
    columns = ["zdjecie", "sesja", "scena", "swiatlo", "klocki", "trafione", "falszywe", "odrzucone", "pominiete",
               "blad_mm_max", "przeswietlone"]  # fmt: skip
    write(folder / "zdjecia.csv", columns, [
        [p.name, p.session, p.scene, p.light, r["truth"], r["hits"], r["false"], r["rejected"], r["silent"],
         max(r["shift"], default=""), "" if r["bright"] is None else r["bright"]]
        for r in rows for p in [r["photo"]]
    ])  # fmt: skip
    write(folder / "progi.csv", ["prog", "trafione", "falszywe", "precision", "recall", "f1"], levels(rows))
    compared = lights(rows)
    data = dict(zbior=name, wynik=t, swiatlo={n: dict(wynik=v, roznica=d) for n, v, d, _ in compared})
    (folder / "wynik.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Detekcja klocków", "",
        f"Zbiór: {name}. Zdjęcia: {t['zdjecia']}, sesje: {len({r['photo'].session for r in rows})}.", "",
        "| Wynik | Wartość (95%) |", "|---|---|",
        f"| Precision | {span(t['precision'], t['precision_95'])} |",
        f"| Recall | {span(t['recall'], t['recall_95'])} |",
        f"| F1 | {number(t['f1'])} |",
        f"| Trafione / fałszywe | {t['trafione']} / {t['falszywe']} |",
        f"| Odrzucone jako niepewne | {t['odrzucone']} |",
        f"| Pominięte bez ostrzeżenia | {t['pominiete']} |",
        f"| Błąd środka, mediana i 95% | {number(t['blad_mm'])} i {number(t['blad_mm_p95'])} mm |",
        f"| Błąd kąta, 95% | {number(t['blad_stopnie_p95'])}° |", "",
        "Przedziały zakładają niezależne klocki. Klocki z jednego zdjęcia są do siebie podobne, "
        "więc prawdziwa niepewność jest większa.", "",
        "## Oświetlenie", "",
        "| Światło | Zdjęcia | Precision | Recall | F1 | Błąd [mm] | Pominięte | Prześwietlone | Zmiana F1 | Zmiana błędu [mm] |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for light, v, d, group in compared:
        bright = [r["bright"] for r in group if r["bright"] is not None]
        lines.append(
            f"| {light} | {v['zdjecia']} | {number(v['precision'])} | {number(v['recall'])} | {number(v['f1'])} "
            f"| {number(v['blad_mm'])} | {v['pominiete']} | {np.mean(bright) if bright else 0:.1%} "
            f"| {number(d and d['f1'], sign=True)} | {number(d and d['blad_mm'], sign=True)} |"
        )
    lines += ["", f"Zmiana jest liczona względem światła „{BASE}” na tych samych scenach.", ""]
    (folder / "raport.md").write_text("\n".join(lines), encoding="utf-8")
    return t


def follow(frames, truth, profile):
    """Śledzenie w kolejnych klatkach. Liczy numery nowe i przejęte od innego przedmiotu."""
    tracker, last, owner, gap, rows = Tracker(), {}, {}, {}, []
    place = None
    for index, image in enumerate(frames):
        # Kamera stoi nieruchomo, więc mapa z pierwszej klatki działa też przy zasłoniętym znaczniku.
        place = place or mapping(profile, image)[1:]
        corrected, (corners, wide, to_mm) = profile.correct(image), place
        marks_now = truth.get(index, {})
        mode = "klocki" if all(m.label == BLOCK for m in marks_now.values()) else "figury"
        found, _, _ = detect(corrected, corners, wide, mode)
        numbers = {id(item): key for key, item in tracker.update([f.item for f in found])}
        keys = list(marks_now)
        matched = pairs([(marks_now[k].label, to_mm(marks_now[k].points)) for k in keys], found)
        for i, key in enumerate(keys):
            if i not in matched:
                gap[key] = gap.get(key, 0) + 1
                rows.append(
                    (index, key, "", "zasłonięty" if marks_now[key].hidden else "niewykryty", gap[key])
                )
                continue
            now = numbers[id(found[matched[i]].item)]
            event = "zgodny"
            if owner.get(now, key) != key:
                event = "pomylony"
            elif last.get(key, now) != now:
                event = "nowy numer"
            rows.append((index, key, now, event, gap.pop(key, 0)))
            last[key] = now
            owner[now] = key
        for key in last.keys() - marks_now.keys():  # poza kadrem albo całkiem zakryty
            gap[key] = gap.get(key, 0) + 1
    return rows


def follow_summary(rows):
    count = {
        name: sum(r[3] == name for r in rows) for name in ("zgodny", "nowy numer", "pomylony", "niewykryty")
    }
    back = [r for r in rows if r[4] and r[2] != ""]
    return dict(
        **count,
        powroty=len(back),
        powroty_zgodne=sum(r[3] == "zgodny" for r in back),
        powroty_pomylone=sum(r[3] == "pomylony" for r in back),
    )


def read_video(path):
    video = cv2.VideoCapture(str(path))
    try:
        while True:
            ok, image = video.read()
            if not ok:
                return
            yield image
    finally:
        video.release()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("photos", help="precision, recall, F1 i wpływ światła")
    for name in ("sheet", "marks", "split", "out"):
        one.add_argument(name, type=Path)
    one.add_argument("--set", choices=(TEST, TUNE), default=TEST, help="domyślnie test")
    two = commands.add_parser("video", help="błędne przypisania numerów")
    for name in ("video", "marks", "out"):
        two.add_argument(name, type=Path)
    two.add_argument(
        "--profile", type=Path, help="profil z Wizji. Bez niego nagranie ma pokazywać całą platformę"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "photos":
            photos = sheet(args.sheet)
            found, _ = marks(args.marks, photos)
            photos = chosen(photos, json.loads(args.split.read_text(encoding="utf-8")), args.set)
            missing = [p.name for p in photos if p.name not in found]
            if missing:
                raise ValueError(f"Brak oznaczeń: {', '.join(missing)}")
            t = report(args.out, [examine(p, found[p.name]) for p in photos], args.set)
            print(f"Precision {number(t['precision'])}, recall {number(t['recall'])}, F1 {number(t['f1'])}")
            print(f"Pominięte bez ostrzeżenia: {t['pominiete']}. Zapisano {args.out}")
            return 0
        frames = read_video(args.video)
        first = next(frames, None)
        if first is None:
            raise ValueError("Nie można odczytać nagrania")
        data = json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else None
        profile = Profile(**data) if data else Profile(first.shape[1::-1], [])
        rows = follow([first, *frames], cvat_video(args.marks), profile)
        args.out.mkdir(parents=True, exist_ok=True)
        write(args.out / "sledzenie.csv", ["klatka", "przedmiot", "numer", "wynik", "przerwa_klatek"], rows)
        s = follow_summary(rows)
        print(
            f"Pomylone numery: {s['pomylony']}, nowe numery: {s['nowy numer']}, niewykryte: {s['niewykryty']}"
        )
        print(f"Powroty po zasłonięciu: {s['powroty']}, z tym samym numerem {s['powroty_zgodne']}")
    except (OSError, cv2.error, KeyError, TypeError, AttributeError, StopIteration, ValueError) as exc:
        parser.error(str(exc) or type(exc).__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

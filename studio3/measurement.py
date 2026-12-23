"""Pomiar podstawy z metadanymi. Zapis obrazu i JSON pozwala odtworzyć go bez kamery."""

import argparse
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import hashlib
import json
import math
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from host.config import BLOCK, BlockConfig
from host.simulation.stability import footprint
from host.simulation.tower import Block, slot
from host.stand import TOWER
from host.vision.platform import TOP

from .alignment import ANGLE_DEG, LIMIT_MM, SPREAD_MM, Misaligned, anchor_text
from .evidence import plane
from .resume import inspect_tower
from .vision import Profile, image_file, inspect
from .watch import locate

SAME_MM = 0.1  # dopuszczalna różnica po odtworzeniu, np. w innej wersji OpenCV
SAME_DEG = 0.1
ZOOM = 6  # px/mm


class Source(Enum):
    CAMERA = "kamera"
    PHOTO = "zdjęcie"
    DEMO = "demonstracja"
    MANUAL = "wpis ręczny"

    @property
    def measured(self):
        return self in (Source.CAMERA, Source.PHOTO)

    @property
    def label(self):
        return f"pomiar • {self.value}" if self.measured else f"{self.value}, bez pomiaru"


@dataclass(frozen=True)
class Origin:
    """Skąd pochodzi klatka. Każde włączenie kamery i każdy plik to nowe źródło."""

    source: Source
    device: str  # "kamera 0", nazwa pliku
    session: str  # losowe ID włączenia kamery albo SHA-256 pliku
    file_time: str | None = None


@dataclass(frozen=True)
class Measurement:
    origin: Origin
    offset: tuple | None  # None oznacza wynik odrzucony
    blocks: list
    camera_xyz: tuple | None
    profile: Profile
    error: str = ""
    time: str = ""
    taken: float = field(default_factory=monotonic, compare=False)
    frame_age_s: float | None = None
    angle_deg: float = 0.0  # wspólny obrót podstawy
    size: BlockConfig = BLOCK

    @property
    def context(self):
        return context(self.origin, self.profile, self.camera_xyz)

    @property
    def anchor(self):
        return "" if self.offset is None else anchor_text(self.offset, self.angle_deg)

    @property
    def age_s(self):
        return monotonic() - self.taken

    def summary(self):
        shifts = [r["shift_mm"] for r in self.blocks]
        spread = [r["spread_mm"] for r in self.blocks]
        return dict(
            offset_mm=self.offset and list(self.offset),
            angle_deg=self.angle_deg if self.offset else None,
            mean_mm=sum(shifts) / len(shifts) if shifts else None,
            max_mm=max(shifts, default=None),
            spread_mm=max(spread, default=None),
        )

    def report(self):
        o = self.origin
        return dict(
            version=1,
            time=self.time,
            source=o.source.value,
            measured=o.source.measured,
            device=dict(name=o.device, session=o.session, file_time=o.file_time),
            size=list(self.profile.size),
            frame_age_s=self.frame_age_s,
            camera_xyz_mm=self.camera_xyz and list(self.camera_xyz),
            matrix=self.profile.matrix,
            distortion=self.profile.distortion,
            limits=dict(block_mm=LIMIT_MM, spread_mm=SPREAD_MM, angle_deg=ANGLE_DEG),
            accepted=self.offset is not None,
            error=self.error,
            result=self.summary(),
            block_mm=list(self.size.size),
            blocks=self.blocks,
        )


def context(origin, profile, camera_xyz):
    """Zmiana dowolnego składnika unieważnia pomiar. Narożniki maty liczy każda klatka."""
    lens = profile and (tuple(profile.size), json.dumps([profile.matrix, profile.distortion]))
    return origin, lens, camera_xyz and tuple(camera_xyz)


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def take(tracks, origin, profile, camera_xyz, frame_age_s=None, size=BLOCK):
    """Mierzy podstawę. Odchylenia poza limitem zwraca jako pomiar odrzucony."""
    lens = Profile(tuple(profile.size), [], profile.matrix, profile.distortion)
    offset, angle, error = None, 0.0, ""
    try:
        _, _, model = inspect_tower(tracks, "auto", camera_xyz, measure=True, size=size)
    except Misaligned as exc:
        rows, error = exc.blocks, str(exc)
    else:
        rows, offset, angle = model["blocks"], tuple(model["base_mm"]), model["base_deg"]
    return Measurement(origin, offset, rows, camera_xyz, lens, error, now(), frame_age_s=frame_age_s, angle_deg=angle, size=size)


def photo_origin(path):
    path = Path(path)
    stamp = datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    return Origin(Source.PHOTO, path.name, hashlib.sha256(path.read_bytes()).hexdigest(), stamp)


def analyse(image, origin, camera_xyz=None, matrix=None, distortion=None, size=BLOCK):
    """Pełna droga od klatki do wyniku, bez okna i bez kamery."""
    profile = Profile(tuple(image.shape[1::-1]), [], matrix, distortion)
    corrected = profile.correct(image)
    corners = plane(locate(corrected), camera_xyz, size.height_mm)
    items, _, mat = inspect(corrected, corners, True, wide=True, size=size)
    return take(list(enumerate(items, 1)), origin, profile, camera_xyz, size=size), mat


def save(path, image, measurement):
    """Tworzy nowy JSON i obok niego klatkę PNG bez strat."""
    path = Path(path)
    picture = path.with_suffix(".png")
    if path.suffix.lower() != ".json":
        raise ValueError("Raport zapisz jako plik .json.")
    if path.exists() or picture.exists():
        raise ValueError("Podaj nową nazwę. Raport nie zastępuje istniejących plików.")
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Nie można zapisać klatki.")
    raw = data.tobytes()
    report = measurement.report()
    report["image"] = dict(file=picture.name, sha256=hashlib.sha256(raw).hexdigest())
    text = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    with picture.open("xb") as stream:
        stream.write(raw)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(text)


def load(path):
    """Czyta raport i klatkę. Zwraca (raport, obraz, pochodzenie)."""
    path = Path(path)
    if path.stat().st_size > 1_000_000:
        raise ValueError("Za duży plik raportu.")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report["version"] != 1:
            raise ValueError("Nieobsługiwana wersja raportu.")
        name, digest = report["image"]["file"], report["image"]["sha256"]
        report["time"] = str(report["time"])
        device, camera = report["device"], report["camera_xyz_mm"]
        if camera is not None and (len(camera) != 3 or not all(math.isfinite(v) for v in camera)):
            raise ValueError("Niepoprawna pozycja kamery w raporcie.")
        result, blocks = report["result"], report["blocks"]
        if result["offset_mm"] is not None and len(result["offset_mm"]) != 2:
            raise ValueError("Niepoprawny wynik w raporcie.")
        for row in blocks:
            if len(row["offset_mm"]) != 2 or type(row["field"]) is not int:
                raise ValueError("Niepoprawne klocki w raporcie.")
        origin = Origin(
            Source(report["source"]), str(device["name"]), str(device["session"]), device.get("file_time")
        )
    except (KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Niepoprawny raport pomiaru: {exc}") from None
    if type(name) is not str or Path(name).name != name or "\\" in name:
        raise ValueError("Klatka musi leżeć obok raportu.")
    picture = path.with_name(name)
    if hashlib.sha256(picture.read_bytes()).hexdigest() != digest:
        raise ValueError("Klatka różni się od zapisanej w raporcie.")
    return report, image_file(picture), origin


def block_of(report):
    """Wymiary klocka z chwili pomiaru. Starsze raporty powstały dla klocka 75 × 25 × 15 mm."""
    try:
        length, width, height = map(float, report.get("block_mm", BLOCK.size))
    except (TypeError, ValueError):
        raise ValueError("Niepoprawne wymiary klocka w raporcie.") from None
    return BlockConfig(length, width, height)


def differences(report, measurement):
    """Lista niezgodności między raportem a ponownym obliczeniem."""
    found = []
    before, after = report["result"]["offset_mm"], measurement.offset
    if (before is None) != (after is None):
        found.append("inna ocena pomiaru")
    elif before is not None and math.dist(before, after) > SAME_MM:
        found.append("inne przesunięcie podstawy")
    turn = report["result"].get("angle_deg")
    if turn is not None and after is not None and abs(turn - measurement.angle_deg) > SAME_DEG:
        found.append("inny obrót podstawy")
    old = {r["field"]: r["offset_mm"] for r in report["blocks"]}
    new = {r["field"]: r["offset_mm"] for r in measurement.blocks}
    if old.keys() != new.keys():
        found.append("inne rozpoznane pola")
    found += [f"pole {k}: inny wynik" for k in sorted(old.keys() & new.keys()) if math.dist(old[k], new[k]) > SAME_MM]
    return found


def replay(path):
    report, image, origin = load(path)
    camera = report["camera_xyz_mm"]
    measurement, mat = analyse(
        image, origin, camera and tuple(camera), report.get("matrix"), report.get("distortion"), block_of(report)
    )
    return report, measurement, mat, differences(report, measurement)


def picture(mat, blocks, size=BLOCK):
    """Podstawa w powiększeniu: przerywany obrys nominalny, pełny zmierzony."""
    x, y = TOWER
    left, top, right, bottom = x - 70, y + 70, x + 70, y - 70  # mm wokół pól 1–3
    crop = mat[2 * (TOP - top) : 2 * (TOP - bottom), 2 * left : 2 * right]
    image = cv2.resize(crop, None, fx=ZOOM / 2, fy=ZOOM / 2, interpolation=cv2.INTER_LINEAR)
    image = cv2.addWeighted(image, 0.55, np.zeros_like(image), 0, 0)

    def pixels(points):
        return np.rint((np.asarray(points) - [left, top]) * [ZOOM, -ZOOM]).astype(np.int32)

    rows = {r["field"]: r for r in blocks}
    for index in range(3):
        nominal = slot(index, size)
        points = pixels(footprint(nominal))
        for a, b in zip(points, np.roll(points, -1, axis=0)):
            a, b = sorted((a, b), key=tuple)  # wspólne krawędzie pól mają te same kreski
            steps = 2 * max(1, int(np.linalg.norm(b - a) / 24))
            marks = np.rint(np.linspace(a, b, steps)).astype(int)
            for p, q in zip(marks[::2], marks[1::2]):
                cv2.line(image, p.tolist(), q.tolist(), (235, 215, 60), 2, cv2.LINE_AA)
        row = rows.get(index + 1)
        if row is None:
            continue
        real = Block(*row["measured_mm"], row["yaw_deg"], size=size)
        bad = row["shift_mm"] > LIMIT_MM or row["spread_mm"] > SPREAD_MM or row["angle_deg"] > ANGLE_DEG
        color = (70, 70, 255) if bad else (60, 190, 255)
        cv2.polylines(image, [pixels(footprint(real))], True, color, 2, cv2.LINE_AA)
        a, b = pixels([row["nominal_mm"], row["measured_mm"]]).tolist()
        cv2.arrowedLine(image, a, b, color, 2, cv2.LINE_AA, tipLength=0.3)
        label = f"{index + 1}: {row['shift_mm']:.1f} mm"
        for ink, width in (((0, 0, 0), 5), ((255, 255, 255), 2)):
            cv2.putText(image, label, (b[0] - 60, b[1] + 34), 0, 0.7, ink, width, cv2.LINE_AA)
    return np.ascontiguousarray(image)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Odtwórz zapisany pomiar podstawy bez kamery")
    parser.add_argument("report", type=Path, help="Raport JSON zapisany w Studio, z klatką PNG obok")
    args = parser.parse_args(argv)
    try:
        report, measurement, _, found = replay(args.report)
    except (OSError, ValueError, cv2.error) as exc:
        parser.error(str(exc))
    print(f"{report['source']} • {report['device']['name']} • {report['time']}")
    for r in measurement.blocks:
        print(f"pole {r['field']}: {r['shift_mm']:.2f} mm, od średniej {r['spread_mm']:.2f} mm, {r['angle_deg']:.1f}°")
    print(measurement.error or f"Podstawa{measurement.anchor} mm")
    print("Niezgodne z raportem: " + ", ".join(found) if found else "Zgodne z raportem")
    if found:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Kalibracja kamery planszą ChArUco z archiwum sesji. Nie łączy się z Uno.

python -m tools.calibrate_camera board plansza.png
python -m tools.calibrate_camera solve zdjecia archiwum --camera 0
python -m tools.calibrate_camera replay archiwum/kalibracja-...
python -m tools.calibrate_camera validate archiwum/kalibracja-... nowe_zdjecia
python -m tools.calibrate_camera precision archiwum/kalibracja-... --mat mata.json --height 15
python -m tools.calibrate_camera heights archiwum/kalibracja-... pomiar.csv --mat mata.json

Sposób wykonania zdjęć i pomiarów: docs/65_kalibracja_kamery.md.
"""

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil

import cv2
import numpy as np

from host.stand import MAT_CORNERS
from host.vision.device import Device, identify
from host.vision.exhibit import detect
from studio3.lens import Board, Plane, describe, error_map, heatmap, project, solve, summary, validate
from studio3.vision import Profile, image_file

SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}
MAT = MAT_CORNERS.astype(float)
NEAR_MM = 25.0  # dalej od pomiaru leży już inny klocek
FIELDS = ["zdjecie", "wysokosc_mm", "x_mm", "y_mm"]


def photos(folder):
    found = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in SUFFIXES)
    if not found:
        raise ValueError(f"Brak zdjęć w {folder}")
    return found


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_image(path, image, dpi=None):
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Nie udało się zapisać obrazu")
    raw = data.tobytes()
    if dpi:
        raw = with_dpi(raw, dpi)
    Path(path).write_bytes(raw)


def with_dpi(png, dpi):
    """Dopisuje rozdzielczość do PNG, żeby program drukujący zachował skalę 1:1."""
    import struct
    import zlib

    per_meter = round(dpi / 0.0254)
    chunk = b"pHYs" + struct.pack(">IIB", per_meter, per_meter, 1)
    return png[:33] + struct.pack(">I", 9) + chunk + struct.pack(">I", zlib.crc32(chunk)) + png[33:]


def archive(folder, target, board=None, device=None, now=None):
    """Liczy kalibrację i zapisuje zdjęcia, parametry i wyniki w nowym katalogu."""
    board, device = board or Board(), device or Device()
    paths = photos(folder)
    result = solve(((p.name, image_file(p)) for p in paths), board)
    hashes = {p.name: digest(p) for p in paths}
    mark = hashlib.sha256("".join(hashes.values()).encode()).hexdigest()[:8]
    now = now or datetime.now().astimezone()
    name = f"kalibracja-{now:%Y%m%d-%H%M%S}-{mark}"
    place = Path(target) / name
    if place.exists():
        raise ValueError(f"Katalog {place} już istnieje")
    (place / "zdjecia").mkdir(parents=True)
    for path in paths:
        shutil.copy2(path, place / "zdjecia" / path.name)
    data = dict(
        wersja=1,
        sesja=name,
        czas=now.isoformat(timespec="seconds"),
        opencv=cv2.__version__,
        kamera=dict(id=device.id, nazwa=device.name),
        plansza=describe(board),
        zdjecia=hashes,
        wynik=summary(result),
    )
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    (place / "sesja.json").write_text(text + "\n", encoding="utf-8")
    profile = result.profile(camera_id=device.id, camera_name=device.name, session=name)
    (place / "profil.json").write_text(profile.dumps() + "\n", encoding="utf-8")
    write_image(place / "mapa.png", heatmap(*error_map(result.views, result.size), result.size))
    (place / "raport.md").write_text(describe_session(data), encoding="utf-8")
    return place, result


def describe_session(data):
    w, camera = data["wynik"], data["kamera"]
    spread = w["odchylenia"]
    lines = [
        f"# Kalibracja kamery • {data['sesja']}",
        "",
        f"Kamera: {camera['nazwa'] or 'bez nazwy'}, identyfikator {camera['id'] or 'nieustalony'}.",
        f"Obraz {w['rozmiar'][0]}×{w['rozmiar'][1]}, OpenCV {data['opencv']}.",
        "",
        "| Wielkość | Wynik |",
        "| --- | ---: |",
        f"| Błąd reprojekcji RMS | {w['rms_px']:.3f} px |",
        f"| Pokrycie kadru | {w['pokrycie']:.0%} |",
        f"| Ogniskowa fx | {w['macierz'][0][0]:.1f} ± {spread['fx']:.1f} px |",
        f"| Ogniskowa fy | {w['macierz'][1][1]:.1f} ± {spread['fy']:.1f} px |",
        f"| Środek obrazu | {w['macierz'][0][2]:.1f} ± {spread['cx']:.1f}; {w['macierz'][1][2]:.1f} ± {spread['cy']:.1f} px |",
        "",
    ]
    lines += [f"- Uwaga: {text}." for text in w["uwagi"]] or [
        "Pokrycie i pochylenia planszy są wystarczające."
    ]
    lines += [
        "",
        "![Mapa błędów](mapa.png)",
        "",
        "| Ujęcie | Narożniki | Pochylenie | RMS |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {v['nazwa']} | {v['narozniki']} | {v['pochylenie_deg']:.0f}° | {v['rms_px']:.3f} px |"
        for v in w["ujecia"]
    ]
    lines += [f"| {v['nazwa']} | pominięte: {v['powod']} | – | – |" for v in w["pominiete"]]
    lines += [
        "",
        "Mały błąd RMS nie dowodzi dokładności poza tymi zdjęciami. Do tego służy `validate` z nowymi ujęciami.",
    ]
    return "\n".join(lines) + "\n"


def load(place):
    data = json.loads((Path(place) / "sesja.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("wersja") != 1:
        raise ValueError("Wymagane archiwum kalibracji w wersji 1")
    return data


def replay(place):
    """Powtarza obliczenia z archiwum. Zwraca listę różnic, pustą przy zgodnym wyniku."""
    place, data = Path(place), load(place)
    found = photos(place / "zdjecia")
    if {p.name: digest(p) for p in found} != data["zdjecia"]:
        return ["zdjęcia różnią się od zapisanych"]
    w = data["wynik"]
    result = solve(((p.name, image_file(p)) for p in found), Board(**data["plansza"]))
    differences = []
    if abs(result.rms - w["rms_px"]) > 0.001:
        differences.append(f"RMS {result.rms:.4f} zamiast {w['rms_px']:.4f} px")
    if np.abs(result.matrix - np.array(w["macierz"])).max() > 0.05:
        differences.append("ogniskowa lub środek obrazu")
    if [v.name for v in result.views] != [v["nazwa"] for v in w["ujecia"]]:
        differences.append("lista użytych ujęć")
    profile = json.loads((place / "profil.json").read_text(encoding="utf-8"))
    if profile["matrix"] != w["macierz"] or profile["distortion"] != w["dystorsja"]:
        differences.append("profil.json nie pochodzi z tej sesji")
    return differences


def read_profile(place):
    return Profile(**json.loads((Path(place) / "profil.json").read_text(encoding="utf-8")))


def check(place, folder):
    """Walidacja na zdjęciach, których nie było w kalibracji."""
    data = load(place)
    paths = photos(folder)
    used = set(data["zdjecia"].values())
    if repeated := [p.name for p in paths if digest(p) in used]:
        raise ValueError(f"Zdjęcia z kalibracji nie sprawdzają jej niezależnie: {', '.join(repeated)}")
    return validate(((p.name, image_file(p)) for p in paths), read_profile(place), Board(**data["plansza"]))


def read_heights(path):
    table = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [name.strip() for name in table.fieldnames or []][:4] != FIELDS:
        raise ValueError(f"Pierwszy wiersz musi zawierać {';'.join(FIELDS)}")
    rows = []
    for line, row in enumerate(table, 2):
        if not (row["zdjecie"] or "").strip():
            continue
        try:
            values = [float((row[name] or "").replace(",", ".")) for name in FIELDS[1:]]
        except ValueError as exc:
            raise ValueError(f"Wiersz {line}: podaj wysokość, X i Y") from exc
        if not np.isfinite(values).all() or not 0 < values[0] <= 300:
            raise ValueError(f"Wiersz {line}: wysokość 0–300 mm")
        rows.append((row["zdjecie"].strip(), *values))
    if not rows:
        raise ValueError("Arkusz nie ma wypełnionych wierszy")
    return rows


def measure_height(image, profile, corners, height, place):
    """Błąd położenia klocka [mm] z poprawką na wysokość i bez niej."""
    flat = profile.correct(image)
    matrix, none = np.asarray(profile.matrix, float), np.zeros(5)
    plane = Plane.fit(MAT, corners, matrix, none)
    result = []
    for level in (height, 0.0):
        lifted, _ = project(
            np.column_stack([MAT, np.full(4, level)]), plane.rotation, plane.shift, matrix, none
        )
        # Większe pole niż mata może wyjść poza kadr, dlatego obraz dostaje margines.
        pad = 400
        wide = cv2.copyMakeBorder(flat, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
        blocks, _ = detect(wide, lifted + pad, annotate=False)
        gaps = [np.array([b.x, b.y]) - place for b in blocks]
        nearest = min(gaps, key=np.linalg.norm, default=None)
        result.append(None if nearest is None or np.linalg.norm(nearest) > NEAR_MM + height else nearest)
    if result[0] is None or np.linalg.norm(result[0]) > NEAR_MM:
        raise ValueError(f"Nie znaleziono klocka w pobliżu ({place[0]:g}, {place[1]:g}) mm")
    return result


def four(corners):
    corners = np.asarray(corners, float)
    if corners.shape != (4, 2) or not np.isfinite(corners).all():
        raise ValueError("Profil maty musi mieć cztery narożniki")
    return corners


def precision(place, corners, height=15.0, click_px=1.0):
    """Niepewność położenia (1σ) w 9 punktach maty: X, Y i odchylenie w mm."""
    if not 0 <= click_px <= 50 or not 0 <= height <= 300:
        raise ValueError("Błąd wskazania 0–50 px, wysokość 0–300 mm")
    profile, w = read_profile(place), load(place)["wynik"]
    plane = Plane.fit(MAT, four(corners), np.asarray(profile.matrix, float), np.zeros(5))
    # Profil opisuje obraz po korekcji dystorsji, a jej niepewność zostaje w kowariancji.
    grid = np.array([(x, y) for y in (150.0, 0.0, -150.0) for x in (180.0, 300.0, 420.0)])
    values = plane.uncertainty(grid, max(click_px, w["sigma_px"]), np.array(w["kowariancja"]), height)
    return [(float(x), float(y), float(mm)) for (x, y), mm in zip(grid, values)]


def heights(place, sheet, corners):
    profile, rows = read_profile(place), []
    corners = four(corners)
    for name, height, x, y in read_heights(sheet):
        image = image_file(Path(sheet).parent / name)
        fixed, plain = measure_height(image, profile, corners, height, np.array([x, y]))
        rows.append(
            (
                name,
                height,
                x,
                y,
                float(np.linalg.norm(fixed)),
                None if plain is None else float(np.linalg.norm(plain)),
            )
        )
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("board", help="plansza PNG do druku 1:1")
    make.add_argument("out", type=Path)
    run = commands.add_parser("solve", help="kalibracja i archiwum sesji")
    run.add_argument("photos", type=Path)
    run.add_argument("archive", type=Path)
    run.add_argument("--camera", type=int, help="numer podłączonej kamery, którą wykonano zdjęcia")
    run.add_argument("--camera-id", default="", help="własny identyfikator, gdy program nie rozpozna kamery")
    run.add_argument("--camera-name", default="")
    for command in (make, run):
        command.add_argument("--square", type=float, default=25.0, help="bok pola zmierzony na wydruku [mm]")
        command.add_argument("--marker", type=float, help="bok znacznika [mm], domyślnie 72%% pola")
    again = commands.add_parser("replay", help="powtórzenie obliczeń z archiwum")
    again.add_argument("session", type=Path)
    test = commands.add_parser("validate", help="kontrola na nowych zdjęciach planszy")
    test.add_argument("session", type=Path)
    test.add_argument("photos", type=Path)
    grid = commands.add_parser("precision", help="niepewność położenia na macie w mm")
    grid.add_argument("session", type=Path)
    grid.add_argument("--mat", type=Path, required=True, help="profil z narożnikami maty zapisany w Wizji")
    grid.add_argument("--height", type=float, default=15.0, help="wysokość górnej powierzchni klocka [mm]")
    grid.add_argument(
        "--click", type=float, default=1.0, help="błąd wskazania narożnika i środka klocka [px]"
    )
    levels = commands.add_parser("heights", help="błąd położenia klocka na kilku wysokościach")
    levels.add_argument("session", type=Path)
    levels.add_argument("sheet", type=Path)
    levels.add_argument("--mat", type=Path, required=True, help="profil z narożnikami maty zapisany w Wizji")
    args = parser.parse_args(argv)
    try:
        if args.command in ("board", "solve"):
            board = Board(square_mm=args.square, marker_mm=args.marker or 0.72 * args.square)
        if args.command == "board":
            write_image(args.out, board.image(), dpi=300)
            print(
                f"Zapisano {args.out}. Wydrukuj w skali 100% i zmierz pole, powinno mieć {args.square:g} mm."
            )
        elif args.command == "solve":
            device = identify(args.camera) if args.camera is not None else Device()
            device = Device(args.camera_id or device.id, args.camera_name or device.name)
            place, result = archive(args.photos, args.archive, board, device)
            print(f"RMS {result.rms:.3f} px, pokrycie {result.covered:.0%}. Zapisano {place}")
            for text in result.warnings:
                print(f"Uwaga: {text}.")
            if not device.id:
                print("Uwaga: nie ustalono identyfikatora kamery. Podaj --camera-id.")
        elif args.command == "replay":
            differences = replay(args.session)
            print("Różnice: " + "; ".join(differences) if differences else "Wynik zgodny z archiwum")
            return int(bool(differences))
        elif args.command == "validate":
            for c in check(args.session, args.photos):
                print(
                    f"{c.name}: {c.control} punktów, {c.rms_px:.3f} px, {c.rms_mm:.3f} mm, najwięcej {c.max_mm:.3f} mm"
                )
        elif args.command == "precision":
            corners = json.loads(args.mat.read_text(encoding="utf-8"))["corners"]
            rows = precision(args.session, corners, args.height, args.click)
            for x, y, mm in rows:
                print(f"X {x:g}, Y {y:g}: ±{mm:.2f} mm")
            print(
                f"Największa niepewność ±{max(mm for *_, mm in rows):.2f} mm (1σ), błąd wskazania {args.click:g} px"
            )
        else:
            corners = json.loads(args.mat.read_text(encoding="utf-8"))["corners"]
            for name, height, _, _, fixed, plain in heights(args.session, args.sheet, corners):
                other = "poza zakresem" if plain is None else f"{plain:.2f} mm"
                print(f"{name}: wysokość {height:g} mm, błąd {fixed:.2f} mm, bez poprawki {other}")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

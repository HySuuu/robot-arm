"""Masy wydruków z arkusza oraz szacunek z ustawień druku. Nie łączy się z Uno.

python -m tools.mass_model                      # szacunek z plików STL
python -m tools.mass_model moje_masy.csv        # sekcja masses do host/config.yaml

Pusty arkusz: docs/masy_wydrukow.csv, opis: docs/58_dynamika.md. Szacunek wymaga pakietu scipy.
"""

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from host.config.models import AppConfig
from host.simulation.assembly import mesh
from host.simulation.inertia import components, tensor
from host.simulation.loads import budget, shoulder_load

DENSITY = 1.27  # g/cm³, PETG
WALL, SKIN = 5 * 0.42, 5 * 0.2  # mm: 5 obrysów o założonej szerokości 0,42 mm i 5 warstw góra/dół
INFILL = 0.40
SPECIAL = dict(
    zebatka=1,
    listwa_przednia=1,
    listwa_tylna=1,
    czop=1,
    czop_lozysko=1,
    szczeka_przednia=0.5,
    szczeka_tylna=0.5,
)
FILES = dict(czop0="czop_lozysko", czop1="czop", czop2="czop")
PRINTS = (
    "obrotnica", "wspornik_A", "wspornik_B", "ramie", "czop0", "przedramie", "czop1", "nadgarstek", "czop2",
    "chwytak_baza", "zebatka", "listwa_przednia", "listwa_tylna", "szczeka_przednia", "szczeka_tylna",
    "adapter_Jenga", "gniazdo_nadgarstka", "pokretlo_blokady",
)  # fmt: skip
OTHER = ("servo1", "servo2", "servo3", "servo4", "servo5", "pret", "osprzet", "klocek")


def voxels(triangles, pitch):
    """Zajętość siatki sześcianów z parzystości przecięć promieni pionowych i jej początek."""
    t = np.asarray(triangles, float)
    low, high = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    size = np.ceil((high - low) / pitch).astype(int) + 1
    flips = np.zeros((size[0], size[1], size[2] + 1), np.int32)
    # Małe przesunięcie promieni omija wierzchołki i krawędzie na równych współrzędnych.
    flat = (t[:, :, :2] - low[:2]) / pitch - 0.5 - np.array([1e-4, 1.37e-4])
    for corner, z in zip(flat, t[:, :, 2]):
        a, b = np.maximum(np.ceil(corner.min(0)), 0).astype(int), np.floor(corner.max(0)).astype(int)
        (ux, uy), (vx, vy) = corner[1] - corner[0], corner[2] - corner[0]
        det = ux * vy - uy * vx
        if (b < a).any() or abs(det) < 1e-12:
            continue
        x, y = np.meshgrid(np.arange(a[0], b[0] + 1), np.arange(a[1], b[1] + 1), indexing="ij")
        dx, dy = x - corner[0, 0], y - corner[0, 1]
        u, v = (dx * vy - dy * vx) / det, (ux * dy - uy * dx) / det
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        level = z[0] + u[inside] * (z[1] - z[0]) + v[inside] * (z[2] - z[0])
        k = np.clip(np.ceil((level - low[2]) / pitch - 0.5), 0, size[2]).astype(int)
        np.add.at(flips, (x[inside], y[inside], k), 1)
    return np.cumsum(flips, 2)[:, :, :-1] % 2 == 1, low


def printed(name, pitch=0.4):
    """Udział materiału i przesunięcie środka masy [mm] względem bryły jednorodnej."""
    from scipy.ndimage import distance_transform_edt

    stl = FILES.get(name, name)
    solid, low = voxels(mesh(stl), pitch)
    solid = np.pad(solid, 1)
    depth = distance_transform_edt(solid, sampling=pitch) - pitch / 2
    # Warstwy góra/dół leżą płasko, bo części drukuje się jak w plikach STL.
    gap = np.arange(1, math.ceil(SKIN / pitch) + 1)
    skin = np.zeros_like(solid)
    for step in gap[gap * pitch <= SKIN + pitch / 2]:
        skin |= ~np.roll(solid, step, 2) | ~np.roll(solid, -step, 2)
    core = solid & (depth > WALL) & ~skin
    weight = np.where(core, SPECIAL.get(stl, INFILL), 1.0) * solid
    grid = [low[i] + (np.arange(n) - 0.5) * pitch for i, n in enumerate(solid.shape)]
    center = np.array([weight.sum(axis=tuple({0, 1, 2} - {i})) @ grid[i] for i in range(3)]) / weight.sum()
    return float(weight.sum() / solid.sum()), center - tensor(mesh(stl))[1]


def estimate():
    """Szacunek masy każdego wydruku [g] i przesunięcia środka masy [mm]."""
    result = {}
    for name in PRINTS:
        share, shift = printed(name)
        volume = tensor(mesh(FILES.get(name, name)))[0]
        result[name] = dict(
            masa_g=float(volume / 1000 * DENSITY * share), udzial=share, przesuniecie_mm=shift.tolist()
        )
    return result


def read(path):
    """Zważone masy w gramach. Puste wiersze są pomijane, n sztuk dzieli wynik ważenia."""
    table = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [n.strip() for n in table.fieldnames or []][:3] != ["element", "sztuk", "masa_g"]:
        raise ValueError("Pierwszy wiersz arkusza musi zawierać element;sztuk;masa_g")
    result = {}
    for line, row in enumerate(table, 2):
        name, text = (row["element"] or "").strip(), (row["masa_g"] or "").strip().replace(",", ".")
        if not text:
            continue
        if name not in (*PRINTS, *OTHER) or name in result:
            raise ValueError(f"Wiersz {line}: nieznany lub powtórzony element {name}")
        try:
            mass = float(text) / int(row["sztuk"])
        except (TypeError, ValueError, ZeroDivisionError):
            mass = math.nan
        if not math.isfinite(mass) or mass <= 0:
            raise ValueError(f"Wiersz {line}: podaj dodatnią masę i liczbę sztuk")
        result[name] = round(mass, 3)
    if not result:
        raise ValueError("Arkusz nie zawiera żadnej masy")
    return result


def section(masses):
    return "masses:\n" + "".join(f"  {name}: {mass:g}\n" for name, mass in masses.items())


def shoulder(masses, fraction=None):
    """Moment grawitacji barku [kgf·cm] przy poziomym ramieniu."""
    return shoulder_load(budget(fraction, masses)[1], (0, 0, 0))[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("csv", type=Path, nargs="?")
    parser.add_argument("--json", type=Path, help="zapis wyniku")
    args = parser.parse_args(argv)
    weighed = {}
    try:
        if args.csv:
            weighed = read(args.csv)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    model = {name: float(row[1]) for name, row in components(AppConfig(), fraction=0.65).items()}
    try:
        guess = estimate()
    except ImportError:
        guess = {}
        print("Bez szacunku z ustawień druku. Wymaga pakietu scipy.")
    print("Element              jedn. 65%   ustawienia druku   zważono [g]")
    for name in PRINTS:
        g = f"{guess[name]['masa_g']:.1f} ({guess[name]['udzial']:.0%})" if guess else "–"
        w = f"{weighed[name]:g}" if name in weighed else "–"
        print(f"{name:20}{model[name]:10.1f}{g:>19}{w:>14}")
    moments = {"jednolite 65%": shoulder({}, 0.65)}
    budgeted = budget()[0]
    if guess:
        moments["ustawienia druku"] = shoulder({n: g["masa_g"] for n, g in guess.items() if n in budgeted})
    if weighed:
        moments["po ważeniu"] = shoulder(weighed)
    print("Bark przy poziomym ramieniu: " + ", ".join(f"{k} {v:.2f}" for k, v in moments.items()) + " kgf·cm")
    if weighed:
        missing = [n for n in PRINTS if n not in weighed]
        if missing:
            print("Nie zważono: " + ", ".join(missing))
        print("\nSekcja do host/config.yaml:\n\n" + section(weighed))
    if args.json:
        args.json.write_text(
            json.dumps(
                dict(zwazone=weighed, szacunek=guess, bark_poziomo_kgf_cm=moments),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return moments


if __name__ == "__main__":
    main()

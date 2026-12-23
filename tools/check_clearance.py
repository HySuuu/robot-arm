"""Pozycje ostrzegawcze, prześwity mocowania i luzy R2 na siatkach STL. Bez ruchu sprzętu.

python -m tools.check_clearance                       raport w terminalu
python -m tools.check_clearance --measured pomiary.csv --json raport.json
"""

import argparse
import json
from pathlib import Path

from host.config import load_config
from host.ik import solve_tip_2d
from host.simulation.assembly import assembly, contacts
from host.simulation.clearance import Scene
from host.simulation.pairs import DESIGNED, excluded
from host.simulation.tolerances import Tolerances, read_measurements

CASES = Path(__file__).resolve().parents[1] / "tests/data/pozycje_ostrzegawcze.json"
MOUNT = ("gniazdo_nadgarstka", "pokretlo_blokady", "adapter_Jenga", "chwytak_baza", "korpus_adaptacyjny")
TURRET = ("obrotnica", "wspornik_A", "wspornik_B")
ROLLS = range(0, 181, 15)
FINGERS = {"Jenga": None, "adaptacyjny": 0}


def angles(r, z, cfg, roll=90, grip=90):
    ik = solve_tip_2d(r, z, desired_pitch_deg=-90, cfg=cfg)
    if not ik.reachable or not ik.within_limits:
        raise ValueError(f"Pozycja R={r} Z={z} mm poza zasięgiem")
    return [90, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, roll, grip]


def warnings(cfg):
    """Pozycje pionowego chwytaka, w których przybliżony test brył zgłasza kontakt."""
    result = []
    for z in range(0, 301, 10):
        for r in range(0, 401, 10):
            try:
                q = angles(r, z, cfg)
            except ValueError:
                continue
            parts = assembly(q, cfg)[0]
            pairs = contacts(parts, plate=False)
            if not pairs:
                continue
            scene = Scene(parts)
            gaps = [scene.gap(*pair) for pair in pairs]
            result.append(
                dict(
                    r=r,
                    z=z,
                    angles=[round(float(v), 6) for v in q],
                    bryly=[list(pair) for pair in pairs],
                    siatki=[dict(para=list(g.pair), mm=round(g.mm, 3)) for g in gaps],
                )
            )
    return result


def mount(cfg, cases):
    """Najmniejszy odstęp mocowania chwytaka od obrotnicy ze wspornikami przy każdym obrocie."""
    result = []
    for case in cases:
        for tool, finger in FINGERS.items():
            best = None
            for roll in ROLLS:
                parts = assembly([*case["angles"][:4], roll, 90], cfg, finger)[0]
                pairs = [(a, b) for a in MOUNT if a in parts for b in TURRET]
                gap = Scene(parts).nearest(pairs)
                if best is None or gap.mm < best[1].mm:
                    best = roll, gap, parts
            result.append((case["r"], case["z"], tool, *best))
    return result


def joints(cfg, tolerances):
    """Luzy między częściami ruchomymi, które druk może zamknąć."""
    result = {}
    for finger in FINGERS.values():
        parts = assembly([90] * 6, cfg, finger)[0]
        scene = Scene(parts)
        for i, a in enumerate(scene.parts):
            for b in scene.parts[i + 1 :]:
                if frozenset((a, b)) in DESIGNED or excluded(a, b) is None or scene.bound(a, b) > 2:
                    continue
                gap = scene.gap(a, b)
                needed = tolerances.surface(a) + tolerances.surface(b)
                if gap.mm <= needed:
                    result[a, b] = gap.mm, needed
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--measured", type=Path, help="CSV z pomiarami suwmiarką")
    parser.add_argument("--print-mm", type=float, default=0.3, help="odchyłka powierzchni wydruku")
    parser.add_argument("--joint-deg", type=float, default=1.0, help="błąd ustawienia osi")
    parser.add_argument("--json", type=Path, help="zapis raportu")
    parser.add_argument("--write-cases", action="store_true", help="odśwież pozycje w tests/data")
    args = parser.parse_args(argv)
    cfg = load_config()
    try:
        measured = read_measurements(args.measured) if args.measured else {}
        tol = Tolerances(args.print_mm, args.joint_deg, measured=measured)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    cases = warnings(cfg)
    if args.write_cases:
        rows = ",\n".join(json.dumps(case, ensure_ascii=False) for case in cases)
        CASES.write_text(f"[\n{rows}\n]\n", encoding="utf-8")
    report = dict(
        zrodlo="model STL, bez pomiaru prototypu",
        tolerancje=dict(druk_mm=tol.print_mm, os_deg=tol.joint_deg, zmierzone=tol.measured),
        pozycje=[],
        mocowanie=[],
        luzy=[],
    )
    print("Pozycje ostrzegawcze • najmniejszy odstęp siatek")
    for case in cases:
        parts = assembly(case["angles"], cfg)[0]
        scene = Scene(parts)
        gap = min((scene.gap(*p) for p in case["bryly"]), key=lambda g: g.mm)
        state = tol.state(parts, gap)
        report["pozycje"].append(
            dict(r=case["r"], z=case["z"], para=gap.pair, mm=gap.mm, zapas=tol.margin(parts, gap), stan=state)
        )
        print(f"R={case['r']} Z={case['z']}  {gap.mm:5.2f} mm  {state:13}{' / '.join(gap.pair)}")
    print("Mocowanie chwytaka od obrotnicy • najgorszy obrót nadgarstka")
    for r, z, tool, roll, gap, parts in mount(cfg, cases):
        state = tol.state(parts, gap)
        report["mocowanie"].append(
            dict(r=r, z=z, chwytak=tool, obrot=roll, para=gap.pair, mm=gap.mm, stan=state)
        )
        print(f"R={r} Z={z}  {tool:12}{roll:4}°  {gap.mm:5.2f} mm  {state:13}{' / '.join(gap.pair)}")
    print("Luzy nie większe niż tolerancja obu wydruków")
    for (a, b), (mm, needed) in sorted(joints(cfg, tol).items(), key=lambda item: item[1][0]):
        report["luzy"].append(dict(para=[a, b], mm=mm, tolerancja=needed))
        print(f"{mm:5.2f} mm przy tolerancji {needed:.2f} mm  {a} / {b}")
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    main()

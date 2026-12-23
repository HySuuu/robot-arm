"""Porównanie metod kontroli kolizji własnych: AABB, OBB i siatki STL.

python -m tools.compare_collisions --poses 2000 --json raport.json
"""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import trimesh

from host.config import load_config
from host.simulation.assembly import assembly, limits, mesh, overlap
from host.simulation.clearance import Scene
from host.simulation.pairs import checked

METHODS = ("AABB", "OBB", "FCL", "trimesh")
REFERENCE = 200  # trimesh sprawdza też wszystkie pary wykluczone, więc trwa dużo dłużej


def surfaces(name, cache={}):  # noqa: B006 - jedna siatka na plik STL
    if name not in cache:
        points = mesh(name).reshape(-1, 3).astype(float)
        cache[name] = trimesh.Trimesh(points, np.arange(len(points)).reshape(-1, 3))
    return cache[name]


def aabb(parts, pairs):
    spans = {n: limits(t) for n, t in parts.items()}
    return {
        (a, b)
        for a, b in pairs
        if np.all(np.minimum(spans[a][1], spans[b][1]) > np.maximum(spans[a][0], spans[b][0]))
    }


def obb(parts, pairs):
    return {(a, b) for a, b in aabb(parts, pairs) if overlap(parts.bounds[a], parts.bounds[b])}


def exact(parts, pairs):
    return set(Scene(parts).contacts(pairs))


def reference(parts, pairs):
    """Niezależna droga przez CollisionManager. Wykrywa tylko przecięcia powierzchni."""
    manager = trimesh.collision.CollisionManager()
    for tag, (name, axes, origin) in parts.poses.items():
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = axes, origin
        manager.add_object(tag, surfaces(name), matrix)
    found = {frozenset(pair) for pair in manager.in_collision_internal(return_names=True)[1]}
    return {pair for pair in pairs if frozenset(pair) in found}


def compare(cfg, count=2000, seed=0):
    rng = np.random.default_rng(seed)
    span = np.array(cfg.joint_limits, float).T
    runs = dict(zip(METHODS, (aabb, obb, exact, reference)))
    times = {name: [] for name in runs}
    flagged, extra, missed = (dict.fromkeys(METHODS, 0) for _ in range(3))
    for index in range(count + 1):
        parts = assembly(rng.uniform(*span), cfg)[0]
        pairs = checked(parts)
        found = {}
        for name, run in runs.items():
            if name == "trimesh" and index > REFERENCE:
                continue
            start = perf_counter()
            found[name] = run(parts, pairs)
            times[name].append(perf_counter() - start)
        if index == 0:
            continue  # pierwszy przebieg buduje drzewa siatek
        truth = found["FCL"]
        for name in found:
            flagged[name] += bool(found[name])
            extra[name] += bool(found[name]) and not truth
            missed[name] += bool(truth - found[name])
    return dict(
        pozycje=count,
        ziarno=seed,
        odniesienie="FCL, siatki STL bez tolerancji wydruku",
        metody={
            name: dict(
                pozycje=len(times[name]) - 1,
                pozycje_z_kontaktem=flagged[name],
                falszywe_alarmy=extra[name],
                pominiete=missed[name],
                mediana_ms=round(1000 * float(np.median(times[name][1:])), 3),
                p95_ms=round(1000 * float(np.percentile(times[name][1:], 95)), 3),
            )
            for name in runs
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--poses", type=int, default=2000, help="liczba losowych pozycji")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--json", type=Path, help="zapis raportu")
    args = parser.parse_args(argv)
    if not 1 <= args.poses <= 100000:
        parser.error("Liczba pozycji 1–100000")
    report = compare(load_config(), args.poses, args.seed)
    print(f"{args.poses} losowych pozycji w limitach osi, odniesienie: {report['odniesienie']}")
    print("Metoda   pozycje  kontakt  fałszywe  pominięte  mediana ms  p95 ms")
    for name, row in report["metody"].items():
        print(
            f"{name:8}{row['pozycje']:8}{row['pozycje_z_kontaktem']:9}{row['falszywe_alarmy']:10}{row['pominiete']:11}"
            f"{row['mediana_ms']:12.3f}{row['p95_ms']:8.3f}"
        )
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    main()

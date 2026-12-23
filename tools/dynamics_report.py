"""Raport dynamiki: porównanie modeli, chwyt klocka, tarcie i wpływ luzów. Nie łączy się z Uno.

python -m tools.dynamics_report raport

Porównanie z PyBullet wymaga Pythona 3.11 i pakietu pybullet. Bez niego powstaje reszta raportu.
"""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from host.config import load_config
from host.simulation.inertia import BLOCK, BODIES, GRIP, bodies, combine, cuboid
from studio3.dynamics import NAMES, UNIT, derivatives, points, solids
from studio3.rigid import carried, inverse_dynamics, joints, signs
from tools.spring_report import STEP, trajectories, write

PAYLOAD = 18.0  # g
WIDTH = 75.0  # mm, trasa wieży chwyta klocek za długi bok
AXES = ("X", "Y", "Z")


def motion(cfg, q, step=STEP):
    """Kąty mechanizmu, prędkości i przyspieszenia w chwili próbki [rad]."""
    dt = np.full(len(q), step)
    ahead, accel = derivatives(q, dt)
    middle = (ahead + np.pad(ahead, ((1, 0), (0, 0)))[:-1]) / 2
    direction = np.radians(signs(cfg))
    return joints(cfg, q), middle[:, :5] * direction, accel[:, :5] * direction


def bullet(cfg, angles, speed, accel, parts, load):
    """Te same bryły i ruch w PyBullet [N·m] albo None bez tego pakietu."""
    try:
        import pybullet  # noqa: F401
    except ImportError:
        return None
    from studio3.physics import world

    k = cfg.kinematics
    tip = np.array([k.l_tool_mm * 1e-3 - GRIP, 0, 0])
    result = np.zeros((len(angles), 5))
    for held in np.unique(load):
        chain = list(parts)
        if held:
            last = parts[4]
            chain[4] = combine([(last.mass, last.center, last.inertia), (held, tip, cuboid(held, BLOCK))])
        with world() as b:
            frames, moments = [], []
            for part in chain:
                values, vectors = np.linalg.eigh(part.inertia)
                vectors[:, 0] *= np.sign(np.linalg.det(vectors))
                frames.append(quaternion(vectors))
                moments.append(values.tolist())
            robot = b.createMultiBody(
                baseMass=0,
                linkMasses=[p.mass for p in chain],
                linkCollisionShapeIndices=[-1] * 5,
                linkVisualShapeIndices=[-1] * 5,
                linkPositions=[
                    [0, 0, k.z_base_mm * 1e-3],
                    [0, 0, 0],
                    [k.l1_mm * 1e-3, 0, 0],
                    [k.l2_mm * 1e-3, 0, 0],
                    [0, 0, 0],
                ],
                linkOrientations=[[0, 0, 0, 1]] * 5,
                linkInertialFramePositions=[p.center.tolist() for p in chain],
                linkInertialFrameOrientations=frames,
                linkParentIndices=[0, 1, 2, 3, 4],
                linkJointTypes=[b.JOINT_REVOLUTE] * 5,
                linkJointAxis=[[0, 0, 1], [0, -1, 0], [0, -1, 0], [0, -1, 0], [1, 0, 0]],
            )
            for i, values in enumerate(moments):
                b.changeDynamics(robot, i, localInertiaDiagonal=values)
            for i in np.flatnonzero(load == held):
                result[i] = b.calculateInverseDynamics(
                    robot, angles[i].tolist(), speed[i].tolist(), accel[i].tolist()
                )
    return result


def quaternion(m):
    """Kwaternion x, y, z, w macierzy obrotu."""
    k = np.array(
        [
            [m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
            [m[1, 0] + m[0, 1], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
            [m[2, 0] + m[0, 2], m[2, 1] + m[1, 2], m[2, 2] - m[0, 0] - m[1, 1], 0],
            [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], np.trace(m)],
        ]
    )
    return np.linalg.eigh(k)[1][:, -1].tolist()


def compare(cfg):
    """Największe momenty kolejnych modeli na wspólnych próbkach [kgf·cm], bez sprężyn."""
    parts = bodies(cfg)
    free = replace(cfg.springs.a, force_n=0.0, rate_n_mm=1e-12)
    bare = replace(cfg, springs=replace(cfg.springs, a=free, b=free))
    for name, _, q in trajectories(cfg):
        if name.startswith("Przegląd"):
            continue
        angles, speed, accel = motion(cfg, q)
        load = PAYLOAD * 1e-3 * carried(cfg, q, WIDTH) if "wieżę" in name else np.full(len(q), PAYLOAD * 1e-3)
        full = inverse_dynamics(cfg, angles, speed, accel, parts, load)
        dt = np.full(len(q), STEP)
        ahead, change = derivatives(q, dt)
        lumped = sum(points(bare, q, dt, load * 1000))
        drives = sum(solids(bare, q, ahead, change, load * 1000, True))
        simulated = bullet(cfg, angles, speed, accel, parts, load)
        rows = {
            "masy punktowe R2": lumped,
            "pełne bryły": full[:, :4] / UNIT,
            "z przekładniami i tarciem": drives,
        }
        gap = None if simulated is None else float(np.abs(full - simulated).max() / UNIT)
        yield name, len(q), rows, gap, load


def tips(cfg, angles):
    """Położenie końcówki [mm] dla tablicy kątów mechanizmu."""
    k = cfg.kinematics
    pitch = np.cumsum(angles[..., 1:4], axis=-1)
    lengths = np.array([k.l1_mm, k.l2_mm, k.l_tool_mm])
    r = (lengths * np.cos(pitch)).sum(-1)
    z = k.z_base_mm + (lengths * np.sin(pitch)).sum(-1)
    return np.stack([r * np.cos(angles[..., 0]), r * np.sin(angles[..., 0]), z], -1)


def backlash(cfg, q, count=20000, seed=0):
    """Błąd końcówki [mm] z luzu osi 0–3.

    Zwraca błąd bez wiedzy o stronie luzu oraz rozrzut po dociśnięciu osi ciężarem.
    Oś dociska ciężar, gdy moment statyczny jest większy niż tarcie suche.
    """
    if not 100 <= count <= 1_000_000:
        raise ValueError("Liczba losowań 100–1000000")
    rng = np.random.default_rng(seed)
    q = np.asarray(q, float)[None]
    angles = joints(cfg, q)
    zero = np.zeros((1, 5))
    torque = solids(cfg, q, np.zeros((1, 6)), np.zeros((1, 6)), np.array([PAYLOAD]), False)[0][0] * UNIT
    pressed = np.abs(torque) > np.array(cfg.drives.coulomb_nm[:4])
    half = np.radians(cfg.drives.backlash_deg[:4]) / 2
    free = rng.uniform(-half, half, (count, 4))
    # Ciężar przesuwa oś przeciwnie do momentu, którym napęd ją podtrzymuje.
    held = np.where(pressed, -np.sign(torque) * half, free)
    nominal = tips(cfg, angles)
    out = []
    for shift in (free, held):
        moved = angles[:, :5] + np.hstack([shift, np.repeat(zero[:, :1], count, 0)])
        out.append(tips(cfg, moved) - nominal)
    return *out, pressed


def spread(errors):
    """p95 odległości od wartości średniej i samo średnie przesunięcie [mm]."""
    mean = errors.mean(0)
    return mean, float(np.percentile(np.linalg.norm(errors - mean, axis=1), 95))


def report(folder, count=20000, seed=0):
    cfg = load_config()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    d = cfg.drives
    lines = [
        "# Raport dynamiki ramienia",
        "",
        "Obliczenie z modelu. "
        + (
            "Parametry napędów pochodzą z pomiaru."
            if d.measured
            else "Bezwładność przekładni, tarcie i luzy są założeniami, nie pomiarem."
        )
        + (f" Zważone elementy: {len(cfg.masses)}." if cfg.masses else " Wydruków nie zważono."),
        "",
        "## Bryły",
        "",
        "| Bryła | Masa | Środek masy X; Y; Z | Bezwładność XX; YY; ZZ |",
        "| --- | ---: | ---: | ---: |",
    ]
    parts = bodies(cfg)
    for name, part in zip(BODIES, parts):
        x, y, z = part.center * 1000
        i = np.diag(part.inertia) * 1e6
        lines.append(
            f"| {name} | {part.mass * 1000:.0f} g | {x:.1f}; {y:.1f}; {z:.1f} mm | {i[0]:.0f}; {i[1]:.0f}; {i[2]:.0f} kg·mm² |"
        )
    # Bezwładność widziana przez napęd: moment przy przyspieszeniu jednostkowym, bez grawitacji.
    q = np.array([cfg.rest_angles], float)
    angles, still = joints(cfg, q), np.zeros((1, 5))
    lines += [
        "",
        "Bezwładność osi w pozycji spoczynkowej z klockiem 18 g:",
        "",
        "| Oś | Ramię | Przekładnia | Udział przekładni |",
        "| --- | ---: | ---: | ---: |",
    ]
    rest = inverse_dynamics(cfg, angles, still, still, parts, PAYLOAD * 1e-3)
    for i, name in enumerate((*NAMES, "Obrót")):
        unit = np.eye(5)[None, i]
        own = float((inverse_dynamics(cfg, angles, still, unit, parts, PAYLOAD * 1e-3) - rest)[0, i])
        gear = d.armature_kg_m2[i]
        lines.append(f"| {name} | {own:.4f} kg·m² | {gear:.4f} kg·m² | {gear / (own + gear):.0%} |")

    lines += [
        "",
        "## Porównanie modeli",
        "",
        "Największy moment w kgf·cm bez sprężyn, na tych samych próbkach co 0,04 s.",
        "",
        "| Trajektoria | Model | " + " | ".join(NAMES) + " |",
        "| --- | --- |" + " ---: |" * 4,
    ]
    table = []
    notes = []
    for name, n, rows, gap, load in compare(cfg):
        for label, values in rows.items():
            lines.append(
                f"| {name} | {label} | " + " | ".join(f"{v:.2f}" for v in np.abs(values).max(0)) + " |"
            )
        difference = np.abs(rows["pełne bryły"] - rows["masy punktowe R2"]).max(0)
        notes.append(
            f"- {name}: {n} próbek, klocek w {np.count_nonzero(load)}. Największa różnica między bryłami a masami punktowymi: "
            + ", ".join(f"{a} {v:.2f}" for a, v in zip(NAMES, difference))
            + " kgf·cm."
        )
        notes.append(
            "- PyBullet nie był dostępny."
            if gap is None
            else f"- Największa różnica między pełnymi bryłami a PyBullet, osie 0–4: {gap:.1e} kgf·cm."
        )
        table += [
            [
                name,
                i,
                i * STEP,
                float(load[i] * 1000),
                *[float(v) for values in rows.values() for v in values[i]],
            ]
            for i in range(n)
        ]
    lines += ["", *notes]
    write(
        folder / "momenty.csv",
        [
            "trajektoria",
            "probka",
            "czas_s",
            "ladunek_g",
            *[f"{m}_{i}_kgf_cm" for m in ("punktowy", "bryly", "napedy") for i in range(4)],
        ],
        table,
    )
    lines += [
        "",
        "## Wpływ luzów na końcówkę",
        "",
        "Luz "
        + ", ".join(f"{a} {v:g}°" for a, v in zip(NAMES, d.backlash_deg))
        + f". {count} losowań, ziarno {seed}.",
        "",
        "| Pozycja | Zasięg | Bez docisku, p95 | Opadnięcie Z | Rozrzut po docisku, p95 | Osie bez docisku |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for label, pose in poses(cfg).items():
        free, held, pressed = backlash(cfg, pose, count, seed)
        mean, rest_spread = spread(held)
        reach = float(np.hypot(*tips(cfg, joints(cfg, np.array([pose], float)))[0, :2]))
        loose = ", ".join(n for n, p in zip(NAMES, pressed) if not p) or "brak"
        lines.append(
            f"| {label} | {reach:.0f} mm | {spread(free)[1]:.2f} mm | {mean[2]:+.2f} mm | {rest_spread:.2f} mm | {loose} |"
        )
    lines += [
        "",
        "Opadnięcie jest stałe dla pozycji, więc można je ująć w kalibracji. Rozrzut po docisku pozostaje.",
        "",
        "Plik momenty.csv: separator to średnik, znak dziesiętny to kropka.",
    ]
    (folder / "raport.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def poses(cfg):
    """Spoczynek oraz skrajne pozycje trajektorii wieży i dalekiego zasięgu."""
    result = {"Spoczynek": cfg.rest_angles}
    for name, _, q in trajectories(cfg):
        if not name.startswith("Przegląd"):
            result[name + ", koniec"] = q[-1]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--samples", type=int, default=20000, help="liczba losowań luzu")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        report(args.folder, args.samples, args.seed)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Zapisano {args.folder / 'raport.md'}")


if __name__ == "__main__":
    main()

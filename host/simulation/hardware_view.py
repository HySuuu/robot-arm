"""Osprzęt poglądowy. Wymiary w mm, lokalne osie zgodne z ramie_robota.scad."""

from functools import lru_cache

import numpy as np

from host.config.models import MOUNT_MM
from host.vision.platform import HEIGHT, LEFT, MARKS, SIDE, TOP, WIDTH

STEEL = (132, 115, 98)
DARK = (63, 49, 39)
SILVER = (229, 222, 209)
BRASS = (56, 167, 245)
BLUE = (184, 104, 35)
WIRE = (36, 118, 250)
RED = (61, 63, 222)
BLACK = (42, 34, 29)
UNIT = np.eye(3)


@lru_cache(maxsize=1)
def cube():
    corners = np.array([[x, y, z] for z in (-0.5, 0.5) for y in (-0.5, 0.5) for x in (-0.5, 0.5)])
    sides = np.array([[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]])
    return corners[sides[:, [[0, 1, 2], [0, 2, 3]]]].reshape(-1, 3, 3)


@lru_cache(maxsize=8)
def cylinder(n):
    angle = np.arange(n) * 2 * np.pi / n
    bottom = np.stack([np.cos(angle), np.sin(angle), np.zeros(n)], axis=1)
    top = bottom + [0, 0, 1]
    b, t = np.roll(bottom, -1, 0), np.roll(top, -1, 0)
    return np.concatenate(
        [
            np.stack(face, 1)
            for face in [
                (bottom, b, t),
                (bottom, t, top),
                (bottom, np.zeros_like(b), b),
                (top, t, np.zeros_like(t) + [0, 0, 1]),
            ]
        ]
    )


def centerline(points, subdivisions=4):
    """Oś przewodu wspólna dla geometrii i pomiarów."""
    p = np.asarray(points, dtype=float)
    # Krzywa Catmulla-Roma przechodzi przez każdy punkt rozgałęzienia.
    q = np.vstack([p[0], p, p[-1]])
    a, b, c, d = (q[i : i + len(p) - 1, None] for i in range(4))
    t = np.arange(subdivisions)[None, :, None] / subdivisions
    curve = b + 0.5 * t * ((c - a) + t * ((2 * a - 5 * b + 4 * c - d) + t * (3 * (b - c) + d - a)))
    return np.vstack([curve.reshape(-1, 3), p[-1]])


def cable(points, radius, subdivisions=4):
    p = centerline(points, subdivisions)
    tangent = np.gradient(p, axis=0)
    tangent /= np.maximum(1e-9, np.linalg.norm(tangent, axis=1, keepdims=True))
    ref = np.eye(3)[np.argmin(np.max(np.abs(tangent), axis=0))]
    u = np.cross(tangent, ref)
    u /= np.maximum(1e-9, np.linalg.norm(u, axis=1, keepdims=True))
    v = np.cross(tangent, u)
    angle = np.arange(6)[None, :, None] * np.pi / 3
    rings = p[:, None, :] + radius * (u[:, None, :] * np.cos(angle) + v[:, None, :] * np.sin(angle))
    a, b = rings[:-1], rings[1:]
    c, d = np.roll(a, -1, 1), np.roll(b, -1, 1)
    return np.stack([a, c, d, a, d, b], axis=2).reshape(-1, 3, 3)


def hardware(frames, wires=True, finger_deg=None, *, paths=None):
    """Zwróć siatki w układzie świata. Elementy nie zmieniają brył kolizyjnych."""
    result = {}

    def lead_mesh(name, points, radius):
        if paths is not None:
            paths[name] = centerline(points)
        put(name, cable(points, radius), WIRE)

    def put(name, tri, color):
        result[name] = (tri.astype(np.float32), color)

    def box(name, origin, mat, center, size, color):
        put(name, (cube() * size + center) @ mat.T + origin, color)

    def disc(name, origin, mat, center, r, h, color, n=12):
        put(name, (cylinder(n) * [r, r, h] + center) @ mat.T + origin, color)

    # New simulation plate. The robot frame and mounting holes stay fixed.
    zero = np.zeros(3)
    cx, cy = LEFT + WIDTH / 2, TOP - HEIGHT / 2
    box("platforma", zero, UNIT, [cx, cy, -3.5], [WIDTH, HEIGHT, 7], STEEL)
    for name, (x, y), color, _, _ in MARKS:
        box("platforma_" + name, zero, UNIT, [x, y, 0.04], [SIDE, SIDE, 0.08], color)
    for i, (x, y) in enumerate([(62, 62), (62, -62), (-62, -62), (25, 62)]):
        disc(f"pokrywa{i}", zero, UNIT, [x, y, 57], 3, 1.8, SILVER, 6)
    for i, (x, y) in enumerate([(45, 55), (45, -55), (-45, -55), (-20, 55)]):
        disc(f"M4_{i}", zero, UNIT, [x, y, -6.2], 2, 10, SILVER)
        disc(f"podkladka_M4_{i}", zero, UNIT, [x, y, 3], 4, 0.8, SILVER)
        disc(f"leb_M4_{i}", zero, UNIT, [x, y, 3.8], 3.5, 4, SILVER)
    box("wylacznik", zero, UNIT, [-40, -70, 26], [25, 5, 31], BLACK)
    box("klawisz", zero, UNIT, [-40, -73, 26], [17, 4, 23], RED)
    box("USB", zero, UNIT, [-68, 30, 18], [13, 13, 10], SILVER)
    box("DC", zero, UNIT, [-68, 53, 35], [14, 12, 11], BLACK)

    def drive(i, origin, mat, kind, horn):
        micro = kind == "MG90S"
        length, width, shaft, ear, thick = (
            (22.8, 12.4, 6, 32.1, 2.5) if micro else (40.9, 20.5, 10.2, 54.5, 2.7)
        )
        flange, height, top = {
            "MG90S": (18.5, 28.4, 14.5),
            "LF20MG": (26, 36.5, 17.5),
            "MG946R": (26.8, 37, 16.9),
        }[kind]
        x = shaft - length / 2
        tag = f"servo{i}_"
        color = BLUE if micro else DARK
        box(tag + kind, origin, mat, [x, 0, height / 2 - flange], [length, width, height], color)
        box(tag + "uszy", origin, mat, [x, 0, thick / 2], [ear, width, thick], color)
        box(
            tag + "pas",
            origin,
            mat,
            [x, 0, 6 - flange],
            [length + 0.3, width + 0.3, 2],
            BRASS if not micro else SILVER,
        )
        disc(tag + "piasta", origin, mat, [0, 0, height - flange - 0.5], 5 if micro else 9, 2.5, color)
        disc(
            tag + "wal",
            origin,
            mat,
            [0, 0, height - flange],
            2.4 if micro else 3,
            top - height + flange,
            BRASS,
        )
        if micro:
            box(tag + "orczyk", origin, horn, [0, 0, top - 1], [33, 4, 2], SILVER)
            disc(tag + "tarcza", origin, mat, [0, 0, top - 2], 3.5, 2, SILVER)
        else:
            disc(tag + "orczyk", origin, mat, [0, 0, top - 3], 11, 3, SILVER, 20)
        disc(tag + "sruba", origin, mat, [0, 0, top], 2.1 if micro else 3, 1.4, BRASS, 6)
        for sx in (-1, 1):
            for sy in (0,) if micro else (-5, 5):
                disc(
                    tag + f"moc{sx}_{sy}",
                    origin,
                    mat,
                    [x + sx * (13.9 if micro else 24.6), sy, thick],
                    1.7 if micro else 2.5,
                    1.5,
                    SILVER,
                    6,
                )
        return origin + mat @ [shaft - length, 0, 4 - flange]

    base, links, grip, gear = frames
    # Lokalna oś Z serw barku, łokcia i nadgarstka wskazuje +Y ogniwa.
    joint = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    exits = [drive(0, np.array([0, 0, 57]), UNIT, "MG946R", base)]
    parent = base
    for i, (origin, axes) in enumerate(links, 1):
        exits.append(
            drive(
                i, origin + parent[:, 1] * 15.5, parent @ joint, "LF20MG" if i < 3 else "MG946R", axes @ joint
            )
        )
        disc(f"czop_srubka{i}", origin, axes @ joint, [0, 0, -42], 3, 2.2, SILVER, 6)
        parent = axes
    # Obrót z SCAD: Rx(90) Ry(90). Wał łączy płytę x=48 ze ścianą x=60.
    roll = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
    wrist, axes = links[2]
    exits.append(drive(4, wrist + 48 * axes[:, 0], axes @ roll, "MG90S", grip @ roll))
    mount = wrist + MOUNT_MM * axes[:, 0]
    if finger_deg is None:
        exits.append(drive(5, mount + grip @ [32, 0, -3], grip, "MG90S", gear))
    else:
        servo = wrist + grip @ [108.5, -20, -5.4]
        motor = grip @ np.diag([1, -1, -1])
        a = np.radians(finger_deg)
        horn = motor @ [[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]
        exits.append(drive(5, servo, motor, "MG90S", horn))
    if wires:
        shoulder, arm = links[0]
        elbow, forearm = links[1]
        entry = np.array([60, -45, 57])
        disc("przepust", zero, UNIT, entry, 6.6, 3, BLACK)
        lead = shoulder + base @ [-38, -38, 0]
        route = [
            entry,
            entry + [0, 0, 34],
            shoulder + base @ [-15, -67, 6],
            lead,
            shoulder + arm @ [15, -47, 12],
            shoulder + arm @ [65, -32, 19],
            elbow + arm @ [-35, -32, 20],
            elbow + arm @ [0, -48, 23],
            elbow + forearm @ [26, -46, 17],
            wrist + forearm @ [-42, -31, 19],
            wrist + forearm @ [0, -49, 21],
            wrist + axes @ [20, -44, 7],
        ]
        if paths is not None:
            paths["wiazka1"] = centerline(route)
        for j, color in enumerate((BLACK, RED, WIRE)):
            put(f"wiazka{j}", cable(np.array(route) + base[:, 1] * (j - 1) * 2.65, 1.48), color)
        for i, k in enumerate([0, 3, 6, 9, 11]):
            p = route[k]
            put(f"odgalezienie{i}", cable([p, p + [0, 0, -10], exits[i] + [0, 0, 5], exits[i]], 1.65), BLACK)
        lead_mesh(
            "chwytak_kabel",
            [
                route[-1],
                wrist + axes @ [36, -49, -20],
                mount + grip @ [8, -35, -37],
                exits[5] + grip @ [0, 0, -12],
                exits[5],
            ],
            1.8,
        )
        for i, (y, z) in enumerate([(30, 18), (53, 35)]):
            put(
                f"zasilanie{i}",
                cable(
                    [
                        [-73, y, z],
                        [-115, y, z],
                        [-123, y + 8, 4],
                        [-175, y + 10, 4],
                        [-200, y + 18, -20],
                        [-245, y + 20, -20],
                    ],
                    2.6,
                ),
                BLACK,
            )
    return result

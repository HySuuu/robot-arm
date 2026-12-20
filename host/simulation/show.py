"""Sekwencje offline i scenariusz przenoszenia klocka."""

from dataclasses import dataclass
import json
import math

import numpy as np

from host.ik import solve_tip_2d
from host.simulation.assembly import rotation
from host.simulation.hardware_view import cube


def validate(rows, cfg):
    if not isinstance(rows, list) or not 2 <= len(rows) <= 200:
        raise ValueError("Sekwencja wymaga od 2 do 200 pozycji.")
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 7
            or any(type(x) not in (int, float) or abs(x) > 10000 or not math.isfinite(x) for x in row)
        ):
            raise ValueError("Podaj czas i sześć kątów.")
        if not 0.1 <= row[0] <= 60 or any(
            not j.min_deg <= x <= j.max_deg for j, x in zip(cfg.joints, row[1:])
        ):
            raise ValueError("Czas lub kąt poza zakresem.")
    return rows


def read_moves(path, cfg):
    if path.stat().st_size > 100000:
        raise ValueError("Plik przekracza 100 kB.")
    return validate(json.loads(path.read_text(encoding="utf-8")), cfg)


def plan(rows, cfg):
    """Wspólny czas sześciu osi dla profilu 3t²−2t³, bez zmiany danych wejściowych."""
    validate(rows, cfg)
    speeds = cfg.firmware.max_speed_deg_s
    ramp = cfg.kinematics.simulation_ramp_s
    result = [rows[0].copy()]
    for previous, row in zip(rows, rows[1:]):
        # Maksima pochodnych profilu na [0, 1] wynoszą 1,5 i 6.
        ratio = max(abs(b - a) / v for a, b, v in zip(previous[1:], row[1:], speeds))
        seconds = max(row[0], 1.5 * ratio, math.sqrt(6 * ratio * ramp))
        if not math.isfinite(seconds):
            raise ValueError("Nie można wyznaczyć czasu ruchu dla tych limitów.")
        result.append([seconds, *row[1:]])
    return result


def sample(rows, elapsed):
    for i, row in enumerate(rows[1:], 1):
        if elapsed < row[0]:
            t = elapsed / row[0]
            t = t * t * (3 - 2 * t)
            return i, [a + (b - a) * t for a, b in zip(rows[i - 1][1:], row[1:])]
        elapsed -= row[0]
    return len(rows), rows[-1][1:]


def jenga(cfg, reverse=False, width=25):
    a, b = (125, 55) if reverse else (55, 125)
    g = cfg.gripper

    def pose(seconds, base, lift, gap):
        ik = solve_tip_2d(150, 1 + lift, desired_pitch_deg=-90, cfg=cfg)
        if not ik.reachable or not ik.within_limits or not g.w_min <= gap <= g.w_max:
            raise ValueError("Scenariusz poza zakresem konfiguracji.")
        grip = 90 + (gap - g.w_center) / (g.mm_per_deg * g.direction)
        return [seconds, base, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, 90, grip]

    wide = width + 12
    return validate(
        [
            pose(1, a, 42, wide),
            pose(1.4, a, 0, wide),
            pose(0.8, a, 0, width),
            pose(1.3, a, 42, width),
            pose(2.4, b, 42, width),
            pose(1.3, b, 0, width),
            pose(0.8, b, 0, wide),
            pose(1.4, b, 42, wide),
        ],
        cfg,
    )


def block(phase, angles, rows, width, tip, axes):
    # Po zamknięciu klocek podąża za szczękami aż do rozpoczęcia otwierania.
    holding = 3 <= phase <= 5
    base = angles[0] if holding else rows[0 if phase < 3 else -1][1]
    frame = rotation(2, base - 90)
    center = tip - 6.5 * axes[:, 0] if holding else frame @ [150, 0, 7.5]
    return (cube() * [100 - width, width, 15]) @ frame.T + center


@dataclass
class Stats:
    runs: int = 0
    seconds: float = 0
    distance: float = 0
    warnings: int = 0

    def observe(self, previous, tip, warning):
        if previous is not None:
            self.distance += float(np.linalg.norm(tip - previous))
        self.warnings += int(bool(warning))

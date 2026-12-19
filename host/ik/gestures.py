"""Wyznaczanie celu IK z punktów dłoni."""

from __future__ import annotations

import numpy as np

from host.config import AppConfig
from host.ik.geometry import (
    IKResult,
)
from host.ik.solver import solve_ik_2d
from host.motion.mapping import (
    GripperCmd,
    RollTracker,
    grip_gesture,
    hand_scale,
    lerp_clamped,
    wrist_pitch_deg,
    wrist_roll_deg,
)


def map_hand_to_angles_ik(
    lm: np.ndarray,
    gripper: GripperCmd,
    config: AppConfig | None = None,
    *,
    keep_level: bool | None = None,
    roll_tracker: RollTracker | None = None,
) -> tuple[list[float], float, float, IKResult]:
    """Etap 2: mapowanie dłoni na kąty 6 serw przez kinematykę odwrotną (r, z)."""
    cfg = config if config is not None else AppConfig()
    m = cfg.mapping
    k = cfg.kinematics
    eff_level = k.keep_gripper_level if keep_level is None else keep_level

    # 0: podstawa (x dłoni)
    a0 = lerp_clamped(float(lm[0, 0]), m.base_x.src, m.base_x.dst)

    # Docelowe (r, z) nadgarstka w mm
    scale = hand_scale(lm)
    target_r = lerp_clamped(scale, m.elbow_scale.src, k.r_range_mm)
    # Wyżej w kadrze (mniejsze y) -> wyżej nad stołem (większe z)
    target_z = lerp_clamped(float(lm[0, 1]), m.shoulder_y.src, (k.z_range_mm[1], k.z_range_mm[0]))

    if eff_level:
        desired_pitch = k.level_pitch_deg
    else:
        desired_pitch = lerp_clamped(wrist_pitch_deg(lm), m.wrist_pitch.src, (-45.0, 45.0))

    ik = solve_ik_2d(target_r, target_z, desired_pitch_deg=desired_pitch, cfg=cfg)

    # 4: obrót chwytaka
    roll = wrist_roll_deg(lm)
    if roll_tracker is not None:
        roll = roll_tracker.update(roll)
    a4 = lerp_clamped(roll, m.wrist_roll.src, m.wrist_roll.dst)
    # 5: chwytak
    a5, grip_mm = gripper.update(grip_gesture(lm))

    angles = cfg.clamp_angles(
        [a0, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, a4, float(a5)]
    )
    return angles, grip_mm, scale, ik

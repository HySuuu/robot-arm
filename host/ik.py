"""Kinematyka prosta i odwrotna (IK) 2D dla barku, łokcia i nadgarstka (Etap 2).

Geometria zgodna ze złożeniem w hardware/cad/ramie_robota.scad:
- oś barku na wysokości ``z_base_mm`` (~109 mm nad stołem),
- ramię ``L1 = 140 mm``, kąt ``theta1`` = elewacja od poziomu w górę (+Z),
- przedramię ``L2 = 120 mm``, kąt ``theta2`` = zgięcie względem przedłużenia ramienia
  (układ elbow-up: ``theta2 <= 0``),
- nadgarstek ``theta3``: łączny kąt pochylenia chwytaka ``phi = theta1 + theta2 + theta3``.
  Aby utrzymać chwytak poziomo (``phi = 0°``): ``theta3 = -(theta1 + theta2)``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from host.config import AppConfig, KinematicsConfig
from host.mapping import (
    GripperCmd,
    RollTracker,
    grip_gesture,
    hand_scale,
    lerp_clamped,
    wrist_pitch_deg,
    wrist_roll_deg,
)


@dataclass(frozen=True)
class ArmPose2D:
    """Współrzędne przegubów w płaszczyźnie bocznej (r, z) [mm]."""

    shoulder: tuple[float, float]
    elbow: tuple[float, float]
    wrist: tuple[float, float]
    tip: tuple[float, float]
    theta1_deg: float
    theta2_deg: float
    theta3_deg: float
    gripper_pitch_deg: float


@dataclass(frozen=True)
class IKResult:
    """Wynik kinematyki odwrotnej 2D wraz z przeliczeniem na kąty serw."""

    target_r_mm: float
    target_z_mm: float
    clamped_r_mm: float
    clamped_z_mm: float
    theta1_deg: float
    theta2_deg: float
    theta3_deg: float
    servo_shoulder_deg: float
    servo_elbow_deg: float
    servo_wrist_deg: float
    reachable: bool
    within_limits: bool
    pose: ArmPose2D


def geom_to_servo(
    theta1_deg: float,
    theta2_deg: float,
    theta3_deg: float,
    kin: KinematicsConfig,
) -> tuple[float, float, float]:
    s1 = kin.shoulder_zero_deg + kin.shoulder_sign * theta1_deg
    s2 = kin.elbow_zero_deg + kin.elbow_sign * theta2_deg
    s3 = kin.wrist_zero_deg + kin.wrist_sign * theta3_deg
    return s1, s2, s3


def servo_to_geom(
    servo1_deg: float,
    servo2_deg: float,
    servo3_deg: float,
    kin: KinematicsConfig,
) -> tuple[float, float, float]:
    t1 = (servo1_deg - kin.shoulder_zero_deg) * kin.shoulder_sign
    t2 = (servo2_deg - kin.elbow_zero_deg) * kin.elbow_sign
    t3 = (servo3_deg - kin.wrist_zero_deg) * kin.wrist_sign
    return t1, t2, t3


def _nearest_feasible_shoulder_elbow(
    r_target: float,
    z_target: float,
    s1_lim: tuple[float, float],
    s2_lim: tuple[float, float],
    kin: KinematicsConfig,
    *,
    coarse_step_deg: float = 1.0,
    fine_step_deg: float = 0.05,
) -> tuple[float, float]:
    """Znajduje kąty serw barku i łokcia (w limitach), dla których nadgarstek jest najbliżej celu.

    Pozycja nadgarstka zależy tylko od barku i łokcia, więc przy przekroczeniu limitów
    lepiej trafić możliwie blisko celu niż przyciąć każde serwo osobno (co potrafi
    przesunąć nadgarstek o kilkadziesiąt mm). Przeszukiwanie siatki w numpy: zgrubne,
    potem dokładne wokół najlepszego punktu.
    """

    def wrist_dist2(s1: np.ndarray, s2: np.ndarray) -> np.ndarray:
        t1 = np.radians((s1 - kin.shoulder_zero_deg) * kin.shoulder_sign)
        t2 = np.radians((s2 - kin.elbow_zero_deg) * kin.elbow_sign)
        r = kin.l1_mm * np.cos(t1) + kin.l2_mm * np.cos(t1 + t2)
        z = kin.z_base_mm + kin.l1_mm * np.sin(t1) + kin.l2_mm * np.sin(t1 + t2)
        return (r - r_target) ** 2 + (z - z_target) ** 2

    def search(lo1: float, hi1: float, lo2: float, hi2: float, step: float) -> tuple[float, float]:
        g1 = np.append(np.arange(lo1, hi1, step), hi1)
        g2 = np.append(np.arange(lo2, hi2, step), hi2)
        m1, m2 = np.meshgrid(g1, g2, indexing="ij")
        idx = np.unravel_index(int(np.argmin(wrist_dist2(m1, m2))), m1.shape)
        return float(m1[idx]), float(m2[idx])

    b1, b2 = search(s1_lim[0], s1_lim[1], s2_lim[0], s2_lim[1], coarse_step_deg)
    span = 2.0 * coarse_step_deg
    return search(
        max(s1_lim[0], b1 - span),
        min(s1_lim[1], b1 + span),
        max(s2_lim[0], b2 - span),
        min(s2_lim[1], b2 + span),
        fine_step_deg,
    )


def forward_kinematics_2d(
    theta1_deg: float,
    theta2_deg: float,
    theta3_deg: float = 0.0,
    kin: KinematicsConfig | None = None,
) -> ArmPose2D:
    """Kinematyka prosta 2D: z kątów geometrycznych wylicza (r, z) przegubów i końcówki."""
    k = kin if kin is not None else KinematicsConfig()
    t1 = math.radians(theta1_deg)
    t12 = math.radians(theta1_deg + theta2_deg)
    phi_deg = theta1_deg + theta2_deg + theta3_deg
    phi = math.radians(phi_deg)

    shoulder = (0.0, k.z_base_mm)
    elbow = (k.l1_mm * math.cos(t1), k.z_base_mm + k.l1_mm * math.sin(t1))
    wrist = (elbow[0] + k.l2_mm * math.cos(t12), elbow[1] + k.l2_mm * math.sin(t12))
    tip = (wrist[0] + k.l_tool_mm * math.cos(phi), wrist[1] + k.l_tool_mm * math.sin(phi))

    return ArmPose2D(
        shoulder=shoulder,
        elbow=elbow,
        wrist=wrist,
        tip=tip,
        theta1_deg=theta1_deg,
        theta2_deg=theta2_deg,
        theta3_deg=theta3_deg,
        gripper_pitch_deg=phi_deg,
    )


def forward_kinematics_from_servos(
    angles: list[float] | tuple[float, ...],
    kin: KinematicsConfig | None = None,
) -> ArmPose2D:
    """Wylicza pozycję 2D ramienia na podstawie 6 kątów serw (kanały 1, 2, 3)."""
    k = kin if kin is not None else KinematicsConfig()
    t1, t2, t3 = servo_to_geom(float(angles[1]), float(angles[2]), float(angles[3]), k)
    return forward_kinematics_2d(t1, t2, t3, k)


def solve_ik_2d(
    r_mm: float,
    z_mm: float,
    *,
    desired_pitch_deg: float | None = None,
    cfg: AppConfig | None = None,
    elbow_up: bool | None = None,
) -> IKResult:
    """Rozwiązuje analityczną IK 2D dla nadgarstka w punkcie ``(r_mm, z_mm)``.

    Jeśli punkt leży poza pierścieniem zasięgu ``[|L1 - L2|, L1 + L2]``, jest płynnie
    rzutowany na najbliższy punkt osiągalny (bez ``NaN`` ani skoków).
    """
    eff_cfg = cfg if cfg is not None else AppConfig()
    k = eff_cfg.kinematics
    use_elbow_up = k.elbow_up if elbow_up is None else elbow_up

    r_in = float(r_mm)
    z_in = float(z_mm)
    r_work = max(0.0, r_in)
    dz = z_in - k.z_base_mm

    d_min = abs(k.l1_mm - k.l2_mm) + 1e-3
    d_max = (k.l1_mm + k.l2_mm) - 1e-3
    dist = math.hypot(r_work, dz)

    reachable = r_in >= 0.0
    if dist < d_min:
        reachable = False
        if dist < 1e-9:
            r_work, dz = d_min, 0.0
        else:
            scale = d_min / dist
            r_work *= scale
            dz *= scale
    elif dist > d_max:
        reachable = False
        scale = d_max / dist
        r_work *= scale
        dz *= scale

    clamped_r = r_work
    clamped_z = k.z_base_mm + dz

    cos_q2 = (r_work * r_work + dz * dz - k.l1_mm * k.l1_mm - k.l2_mm * k.l2_mm) / (
        2.0 * k.l1_mm * k.l2_mm
    )
    cos_q2 = max(-1.0, min(1.0, cos_q2))

    q2_abs = math.acos(cos_q2)
    q2 = -q2_abs if use_elbow_up else q2_abs
    q1 = math.atan2(dz, r_work) - math.atan2(
        k.l2_mm * math.sin(q2),
        k.l1_mm + k.l2_mm * math.cos(q2),
    )

    theta1_deg = math.degrees(q1)
    theta2_deg = math.degrees(q2)

    target_pitch = k.level_pitch_deg if desired_pitch_deg is None else float(desired_pitch_deg)
    theta3_deg = target_pitch - (theta1_deg + theta2_deg)

    s1_raw, s2_raw, s3_raw = geom_to_servo(theta1_deg, theta2_deg, theta3_deg, k)
    j1, j2, j3 = eff_cfg.joints[1], eff_cfg.joints[2], eff_cfg.joints[3]
    s1 = j1.clamp(s1_raw)
    s2 = j2.clamp(s2_raw)

    arm_within = abs(s1 - s1_raw) <= 1e-6 and abs(s2 - s2_raw) <= 1e-6
    if not arm_within:
        # Priorytet: położenie nadgarstka. Najbliższy punkt osiągalny w limitach serw.
        s1, s2 = _nearest_feasible_shoulder_elbow(
            clamped_r,
            clamped_z,
            (j1.min_deg, j1.max_deg),
            (j2.min_deg, j2.max_deg),
            k,
        )
        t1_new, t2_new, _ = servo_to_geom(s1, s2, 0.0, k)
        theta3_deg = target_pitch - (t1_new + t2_new)
        _, _, s3_raw = geom_to_servo(t1_new, t2_new, theta3_deg, k)
    s3 = j3.clamp(s3_raw)

    within_limits = arm_within and abs(s3 - s3_raw) <= 1e-6

    # Przelicz rzeczywistą pozę po przycięciu do limitów serw
    t1_eff, t2_eff, t3_eff = servo_to_geom(s1, s2, s3, k)
    pose = forward_kinematics_2d(t1_eff, t2_eff, t3_eff, k)

    return IKResult(
        target_r_mm=r_in,
        target_z_mm=z_in,
        clamped_r_mm=clamped_r,
        clamped_z_mm=clamped_z,
        theta1_deg=t1_eff,
        theta2_deg=t2_eff,
        theta3_deg=t3_eff,
        servo_shoulder_deg=s1,
        servo_elbow_deg=s2,
        servo_wrist_deg=s3,
        reachable=reachable,
        within_limits=within_limits,
        pose=pose,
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


def render_arm_2d_view(
    angles: list[float] | tuple[float, ...],
    cfg: AppConfig,
    *,
    ik: IKResult | None = None,
    grip_mm: float = 47.5,
    width: int = 440,
    height: int = 380,
) -> np.ndarray:
    """Renderuje boczny przekrój 2D ramienia (r, z) w OpenCV (bez dodatkowych bibliotek)."""
    import cv2

    k = cfg.kinematics
    pose = forward_kinematics_from_servos(angles, k)

    canvas = np.full((height, width, 3), 24, dtype=np.uint8)

    # Skala: r w [-60 .. 380] mm, z w [-25 .. 340] mm
    scale_px = min((width - 60) / 420.0, (height - 70) / 365.0)
    origin_x = 65
    origin_y = height - 45

    def to_px(r_val: float, z_val: float) -> tuple[int, int]:
        return (int(round(origin_x + r_val * scale_px)), int(round(origin_y - z_val * scale_px)))

    # Siatka co 50 mm
    for r_g in range(-50, 400, 50):
        x = to_px(r_g, 0)[0]
        cv2.line(canvas, (x, 25), (x, origin_y), (42, 42, 42), 1)
    for z_g in range(0, 350, 50):
        y = to_px(0, z_g)[1]
        cv2.line(canvas, (20, y), (width - 15, y), (42, 42, 42), 1)

    # Stół (z = 0)
    cv2.line(canvas, (15, origin_y), (width - 15, origin_y), (110, 110, 110), 2)

    # Skrzynka podstawy + kolumna do barku
    box_tl = to_px(-45.0, 52.0)
    box_br = to_px(45.0, 0.0)
    cv2.rectangle(canvas, box_tl, box_br, (85, 85, 95), -1)
    cv2.rectangle(canvas, box_tl, box_br, (140, 140, 150), 1)
    p_sh = to_px(*pose.shoulder)
    cv2.line(canvas, to_px(0.0, 52.0), p_sh, (160, 130, 90), 5)

    # Zasięg teoretyczny L1 + L2 (łuk roboczy nad stołem)
    rad_max = int(round((k.l1_mm + k.l2_mm) * scale_px))
    cv2.circle(canvas, p_sh, rad_max, (55, 65, 55), 1)

    # Strefa robocza IK (prostokąt r_range x z_range)
    ws_tl = to_px(k.r_range_mm[0], k.z_range_mm[1])
    ws_br = to_px(k.r_range_mm[1], k.z_range_mm[0])
    cv2.rectangle(canvas, ws_tl, ws_br, (60, 90, 60), 1)

    # Cel IK (jeśli aktywny)
    if ik is not None:
        p_tgt = to_px(ik.target_r_mm, ik.target_z_mm)
        col = (0, 230, 120) if (ik.reachable and ik.within_limits) else (0, 190, 255)
        cv2.drawMarker(canvas, p_tgt, col, cv2.MARKER_CROSS, 12, 2)

    # Człony: ramię (L1), przedramię (L2), chwytak
    p_el = to_px(*pose.elbow)
    p_wr = to_px(*pose.wrist)
    p_tip = to_px(*pose.tip)

    cv2.line(canvas, p_sh, p_el, (0, 140, 255), 6)
    cv2.line(canvas, p_el, p_wr, (0, 190, 255), 5)
    grip_col = (0, 230, 100) if grip_mm > 30.0 else (0, 80, 255)
    cv2.line(canvas, p_wr, p_tip, grip_col, 3)

    # Przeguby
    for pt in (p_sh, p_el, p_wr):
        cv2.circle(canvas, pt, 5, (240, 240, 240), -1)
        cv2.circle(canvas, pt, 5, (40, 40, 40), 1)
    cv2.circle(canvas, p_tip, 4, grip_col, -1)

    # Opisy tekstowe
    mode_txt = "TRYB: IK (Etap 2)" if ik is not None else "TRYB: BEZPOSREDNI (Etap 1)"
    cv2.putText(canvas, mode_txt, (12, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 255, 180), 1)
    cv2.putText(
        canvas,
        f"Nadgarstek: r={pose.wrist[0]:.0f}mm z={pose.wrist[1]:.0f}mm | phi={pose.gripper_pitch_deg:+.1f}st",
        (12, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.44,
        (220, 220, 220),
        1,
    )
    cv2.putText(
        canvas,
        f"Serwa: bark={angles[1]:.0f} lok={angles[2]:.0f} nadg={angles[3]:.0f} chwyt={grip_mm:.0f}mm",
        (12, height - 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.43,
        (180, 220, 255),
        1,
    )
    return canvas

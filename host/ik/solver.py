"""Rozwiązywanie kinematyki odwrotnej z limitami serw."""

from __future__ import annotations

import math

import numpy as np

from host.config import AppConfig, KinematicsConfig
from host.ik.geometry import (
    IKResult,
    forward_kinematics_2d,
    geom_to_servo,
    servo_to_geom,
)
from host.units import Deg, Mm, Rad, ServoDeg, to_deg


def _nearest_feasible_shoulder_elbow(
    r_target: float,
    z_target: float,
    s1_lim: tuple[float, float],
    s2_lim: tuple[float, float],
    kin: KinematicsConfig,
    *,
    coarse_step_deg: float = 1.0,
    fine_step_deg: float = 0.05,
) -> tuple[ServoDeg, ServoDeg]:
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

    def search(lo1: float, hi1: float, lo2: float, hi2: float, step: float) -> tuple[ServoDeg, ServoDeg]:
        g1 = np.append(np.arange(lo1, hi1, step), hi1)
        g2 = np.append(np.arange(lo2, hi2, step), hi2)
        m1, m2 = np.meshgrid(g1, g2, indexing="ij")
        idx = np.unravel_index(int(np.argmin(wrist_dist2(m1, m2))), m1.shape)
        return ServoDeg(float(m1[idx])), ServoDeg(float(m2[idx]))

    b1, b2 = search(s1_lim[0], s1_lim[1], s2_lim[0], s2_lim[1], coarse_step_deg)
    span = 2.0 * coarse_step_deg
    return search(
        max(s1_lim[0], b1 - span),
        min(s1_lim[1], b1 + span),
        max(s2_lim[0], b2 - span),
        min(s2_lim[1], b2 + span),
        fine_step_deg,
    )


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

    cos_q2 = (r_work * r_work + dz * dz - k.l1_mm * k.l1_mm - k.l2_mm * k.l2_mm) / (2.0 * k.l1_mm * k.l2_mm)
    cos_q2 = max(-1.0, min(1.0, cos_q2))

    q2_abs = math.acos(cos_q2)
    q2 = -q2_abs if use_elbow_up else q2_abs
    q1 = math.atan2(dz, r_work) - math.atan2(
        k.l2_mm * math.sin(q2),
        k.l1_mm + k.l2_mm * math.cos(q2),
    )

    theta1_deg = to_deg(Rad(q1))
    theta2_deg = to_deg(Rad(q2))

    target_pitch = k.level_pitch_deg if desired_pitch_deg is None else float(desired_pitch_deg)
    theta3_deg = Deg(target_pitch - (theta1_deg + theta2_deg))

    s1_raw, s2_raw, s3_raw = geom_to_servo(theta1_deg, theta2_deg, theta3_deg, k)
    j1, j2, j3 = eff_cfg.joints[1], eff_cfg.joints[2], eff_cfg.joints[3]
    s1 = ServoDeg(j1.clamp(s1_raw))
    s2 = ServoDeg(j2.clamp(s2_raw))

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
        t1_new, t2_new, _ = servo_to_geom(s1, s2, ServoDeg(0.0), k)
        theta3_deg = Deg(target_pitch - (t1_new + t2_new))
        _, _, s3_raw = geom_to_servo(t1_new, t2_new, theta3_deg, k)
    s3 = ServoDeg(j3.clamp(s3_raw))

    within_limits = arm_within and abs(s3 - s3_raw) <= 1e-6

    # Przelicz rzeczywistą pozę po przycięciu do limitów serw
    t1_eff, t2_eff, t3_eff = servo_to_geom(s1, s2, s3, k)
    pose = forward_kinematics_2d(t1_eff, t2_eff, t3_eff, k)

    return IKResult(
        target_r_mm=Mm(r_in),
        target_z_mm=Mm(z_in),
        clamped_r_mm=Mm(clamped_r),
        clamped_z_mm=Mm(clamped_z),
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


def solve_tip_2d(r_mm: float, z_mm: float, *, desired_pitch_deg: float, cfg: AppConfig) -> IKResult:
    """Cel w środku między końcami szczęk. Wynik IK opisuje nadgarstek. Pomija boczne przesunięcie TCP."""
    if not all(map(math.isfinite, (r_mm, z_mm, desired_pitch_deg))):
        raise ValueError("Cel i kąt muszą być skończone.")
    pitch = math.radians(desired_pitch_deg)
    length = cfg.kinematics.l_tool_mm
    wrist_r = r_mm - length * math.cos(pitch)
    if wrist_r < -1e-8:
        raise ValueError("Cel wymaga nadgarstka za osią podstawy.")
    return solve_ik_2d(max(0, wrist_r), z_mm - length * math.sin(pitch),
                       desired_pitch_deg=desired_pitch_deg, cfg=cfg)


def solve_tcp(xyz, *, pitch_deg: float, roll_deg: float, cfg: AppConfig) -> tuple[float, IKResult]:
    """Kąt podstawy i IK dla TCP w punkcie xyz, razem z bocznym przesunięciem z profilu narzędzia."""
    x, y, z = map(float, xyz)
    _, side, up = cfg.tool.offset
    if side == up == 0:
        ik = solve_tip_2d(math.hypot(x, y), z, desired_pitch_deg=pitch_deg, cfg=cfg)
        return 90 + math.degrees(math.atan2(y, x)), ik
    if not all(map(math.isfinite, (x, y, z, pitch_deg, roll_deg))):
        raise ValueError("Cel i kąt muszą być skończone.")
    roll, pitch = math.radians(roll_deg - 90), math.radians(pitch_deg)
    # Obrót osi 5 rozkłada przesunięcie na kierunek boczny i leżący w płaszczyźnie ramienia.
    side, up = side * math.cos(roll) - up * math.sin(roll), side * math.sin(roll) + up * math.cos(roll)
    distance = math.hypot(x, y)
    if distance <= abs(side):
        raise ValueError("Cel zbyt blisko osi podstawy dla tego narzędzia.")
    r = math.sqrt(distance**2 - side**2)
    length = cfg.kinematics.l_tool_mm
    wrist_r = r - length * math.cos(pitch) + up * math.sin(pitch)
    wrist_z = z - length * math.sin(pitch) - up * math.cos(pitch)
    if wrist_r < -1e-8:
        raise ValueError("Cel wymaga nadgarstka za osią podstawy.")
    ik = solve_ik_2d(max(0, wrist_r), wrist_z, desired_pitch_deg=pitch_deg, cfg=cfg)
    return 90 + math.degrees(math.atan2(y, x) - math.atan2(side, r)), ik

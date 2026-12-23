"""Podgląd boczny ramienia."""

from __future__ import annotations

import numpy as np

from host.config import AppConfig
from host.ik.geometry import (
    IKResult,
    forward_kinematics_from_servos,
)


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

    radius = k.l1_mm + k.l2_mm + k.l_tool_mm
    scale_px = min((width - 80) / radius, (height - 65) / (radius + k.z_base_mm))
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
    box_tl = to_px(-45.0, 59.0)
    box_br = to_px(45.0, 7.0)
    cv2.rectangle(canvas, box_tl, box_br, (85, 85, 95), -1)
    cv2.rectangle(canvas, box_tl, box_br, (140, 140, 150), 1)
    p_sh = to_px(*pose.shoulder)
    cv2.line(canvas, to_px(0.0, 59.0), p_sh, (160, 130, 90), 5)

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

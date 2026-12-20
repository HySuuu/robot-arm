"""Ograniczenia parametrów i zależności między sekcjami."""

from __future__ import annotations

import math

from host.config.models import (
    NUM_JOINTS,
    AppConfig,
)


def validate_config(cfg: AppConfig) -> None:
    if len(cfg.joints) != NUM_JOINTS:
        raise ValueError(f"Wymagane jest dokładnie {NUM_JOINTS} przegubów (jest {len(cfg.joints)}).")
    for expected_ch, j in enumerate(cfg.joints):
        if j.channel != expected_ch:
            raise ValueError(f"Przegub na indeksie {expected_ch} ma nieprawidłowy kanał {j.channel}.")
        if not (0.0 <= j.min_deg <= j.max_deg <= 180.0):
            raise ValueError(
                f"Nieprawidłowe limity przegubu '{j.name}': [{j.min_deg}, {j.max_deg}] "
                f"(wymagane 0 <= min <= max <= 180)."
            )
        if not (j.min_deg <= j.rest_deg <= j.max_deg):
            raise ValueError(
                f"Pozycja spoczynkowa przegubu '{j.name}' ({j.rest_deg}) "
                f"poza zakresem [{j.min_deg}, {j.max_deg}]."
            )

    g = cfg.gripper
    if g.direction not in (-1, 1):
        raise ValueError(f"gripper.direction musi wynosić 1 lub -1 (jest {g.direction}).")
    if g.mm_per_deg <= 0:
        raise ValueError("gripper.mm_per_deg musi być dodatnie.")
    if not (0.0 < g.w_min < g.w_max):
        raise ValueError("Wymagane 0 < gripper.w_min < gripper.w_max.")
    if g.hold_frames < 1:
        raise ValueError("gripper.hold_frames musi wynosić co najmniej 1.")
    if not (g.w_min <= g.w_center <= g.w_max):
        raise ValueError("gripper.w_center musi mieścić się w [w_min, w_max].")
    if not (g.w_min <= g.close_mm <= g.w_max and g.w_min <= g.open_mm <= g.w_max):
        raise ValueError("gripper.open_mm i gripper.close_mm muszą mieścić się w [w_min, w_max].")

    f = cfg.filter
    if not (0.0 < f.ema_alpha <= 1.0):
        raise ValueError(f"filter.ema_alpha musi należeć do przedziału (0, 1] (jest {f.ema_alpha}).")
    if f.deadband_deg < 0.0:
        raise ValueError(f"filter.deadband_deg nie może być ujemne (jest {f.deadband_deg}).")
    if f.reset_after_lost_s < 0.0:
        raise ValueError("filter.reset_after_lost_s nie może być ujemne.")

    c = cfg.camera
    if c.index < 0 or c.width <= 0 or c.height <= 0 or c.fps <= 0:
        raise ValueError("camera.index >= 0 oraz camera.width, height, fps > 0 są wymagane.")
    mp = cfg.mediapipe
    for name in ("min_detection_confidence", "min_presence_confidence", "min_tracking_confidence"):
        val = getattr(mp, name)
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"mediapipe.{name} musi należeć do [0, 1] (jest {val}).")

    if (
        cfg.serial.baudrate <= 0
        or not math.isfinite(cfg.serial.send_hz)
        or cfg.serial.send_hz <= 0
        or cfg.serial.watchdog_ms <= 0
    ):
        raise ValueError("Parametry serial (baudrate, send_hz, watchdog_ms) muszą być dodatnie.")
    if cfg.kinematics.l1_mm <= 0 or cfg.kinematics.l2_mm <= 0:
        raise ValueError("Długości członów kinematics.l1_mm i l2_mm muszą być dodatnie.")
    k = cfg.kinematics
    if not all(map(math.isfinite, (k.l1_mm, k.l2_mm, k.l_tool_mm, k.z_base_mm))):
        raise ValueError("Wymiary ramienia muszą być skończone.")
    if not 0.01 <= k.simulation_ramp_s <= 60:
        raise ValueError("kinematics.simulation_ramp_s musi należeć do zakresu 0,01–60 s.")
    if k.l_tool_mm < 0 or k.z_base_mm < 0:
        raise ValueError("kinematics.l_tool_mm i z_base_mm nie mogą być ujemne.")
    if k.r_range_mm[0] <= 0 or k.r_range_mm[0] >= k.r_range_mm[1]:
        raise ValueError("Wymagane 0 < kinematics.r_range_mm[0] < r_range_mm[1].")
    if k.z_range_mm[0] >= k.z_range_mm[1]:
        raise ValueError("Wymagane kinematics.z_range_mm[0] < z_range_mm[1].")
    if k.shoulder_sign not in (-1, 1) or k.elbow_sign not in (-1, 1) or k.wrist_sign not in (-1, 1):
        raise ValueError("Znaki kinematics.*_sign muszą wynosić 1 lub -1.")

    fw = cfg.firmware
    if fw.startup_delay_ms < 0 or fw.loop_dt_ms <= 0:
        raise ValueError("firmware.startup_delay_ms >= 0 i firmware.loop_dt_ms > 0 są wymagane.")
    if len(fw.max_speed_deg_s) != NUM_JOINTS or any(not math.isfinite(s) or s <= 0 for s in fw.max_speed_deg_s):
        raise ValueError(f"firmware.max_speed_deg_s musi mieć {NUM_JOINTS} dodatnich wartości.")
    if len(fw.pulse_min_us) != NUM_JOINTS or len(fw.pulse_max_us) != NUM_JOINTS:
        raise ValueError(f"firmware.pulse_min_us i pulse_max_us muszą mieć po {NUM_JOINTS} wartości.")
    for ch, (pmin, pmax) in enumerate(zip(fw.pulse_min_us, fw.pulse_max_us)):
        if not (300 <= pmin < pmax <= 3000):
            raise ValueError(f"Nieprawidłowy zakres impulsów PWM na kanale {ch}: [{pmin}, {pmax}] µs.")
    if not (0 <= fw.fsr_threshold <= 1023):
        raise ValueError("firmware.fsr_threshold musi mieścić się w [0, 1023].")
    if not (0 <= fw.fsr_release <= 1023):
        raise ValueError("firmware.fsr_release musi mieścić się w [0, 1023].")
    if fw.fsr_threshold > 0 and fw.fsr_release >= fw.fsr_threshold:
        raise ValueError("firmware.fsr_release musi być mniejsze niż firmware.fsr_threshold.")
    if fw.fsr_open_margin_deg < 0.0:
        raise ValueError("firmware.fsr_open_margin_deg nie może być ujemne.")

"""Ograniczenia parametrów i zależności między sekcjami."""

from __future__ import annotations

import math

from host.config.models import (
    NUM_JOINTS,
    AppConfig,
)

LAYER_GAP_MM = 3.0  # różnica długości klocka i trzech szerokości


def _validate_block(cfg: AppConfig) -> None:
    b = cfg.block
    if not all(math.isfinite(v) and v > 0 for v in (*b.size, b.mass_g)):
        raise ValueError("block: wymiary i masa muszą być dodatnie.")
    if not (math.isfinite(b.gap_mm) and b.gap_mm >= 0):
        raise ValueError("block: odstęp nie może być ujemny.")
    if not b.length_mm > b.width_mm >= b.height_mm >= 5:
        raise ValueError("block: wymagane długość > szerokość >= wysokość >= 5 mm.")
    layer = 3 * b.width_mm + 2 * b.gap_mm
    if abs(b.length_mm - layer) > LAYER_GAP_MM:
        raise ValueError(
            f"block: trzy szerokości z odstępami ({layer:g} mm) muszą dać długość klocka "
            f"({b.length_mm:g} mm) z dokładnością do {LAYER_GAP_MM:g} mm."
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

    _validate_block(cfg)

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
    if f.kind not in ("ema", "one_euro", "kalman"):
        raise ValueError(f"filter.kind: ema, one_euro albo kalman (jest {f.kind!r}).")
    for name, high in (("min_cutoff_hz", 100.0), ("kalman_noise_deg", 90.0), ("kalman_accel_deg_s2", 1e6)):
        if not 0.0 < getattr(f, name) <= high:
            raise ValueError(f"filter.{name} musi być dodatnie i nie większe niż {high:g}.")
    if not 0.0 <= f.beta <= 10.0:
        raise ValueError("filter.beta musi należeć do [0, 10].")
    if not 0.0 <= f.max_deadband_deg <= 15.0:
        raise ValueError("filter.max_deadband_deg musi należeć do [0, 15].")
    if not 0.0 <= f.recover_deg_s <= 1000.0:
        raise ValueError("filter.recover_deg_s musi należeć do [0, 1000].")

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

    p = cfg.power
    if any(not math.isfinite(v) or v <= 0 for v in (p.voltage_v, p.supply_a, p.switch_a, p.driver_a)):
        raise ValueError("Napięcie i prądy w sekcji power muszą być dodatnie i skończone.")
    if not 4.8 <= p.voltage_v <= 6.0:
        raise ValueError("power.voltage_v poza zakresem zasilania Motorino i serw 4,8–6,0 V.")

    for side, s in (("a", cfg.springs.a), ("b", cfg.springs.b)):
        if len(s.arm_mm) != 2 or len(s.bracket_mm) != 2:
            raise ValueError(f"springs.{side}: zaczep to dwie liczby.")
        if not all(math.isfinite(v) for v in (s.free_mm, s.force_n, s.rate_n_mm, *s.arm_mm, *s.bracket_mm)):
            raise ValueError(f"springs.{side}: wartości muszą być skończone.")
        if s.free_mm <= 0 or s.force_n < 0 or s.rate_n_mm <= 0:
            raise ValueError(f"springs.{side}: długość i sztywność muszą być dodatnie, a siła nieujemna.")
        if math.hypot(*s.arm_mm) <= math.hypot(*s.bracket_mm):
            raise ValueError(f"springs.{side}: zaczep na ramieniu musi leżeć dalej od osi niż na wsporniku.")

    d = cfg.drives
    for name in ("armature_kg_m2", "coulomb_nm", "viscous_nm_s", "backlash_deg"):
        values = getattr(d, name)
        if len(values) != 5 or any(not math.isfinite(v) or v < 0 for v in values):
            raise ValueError(f"drives.{name}: podaj 5 nieujemnych liczb dla osi 0–4.")
    if any(not math.isfinite(v) or v <= 0 for v in cfg.masses.values()):
        raise ValueError("masses: masa w gramach musi być dodatnia.")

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

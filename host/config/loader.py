"""Ładowanie i walidacja konfiguracji z host/config.yaml."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any

import yaml

from host.config.models import (
    AppConfig,
    AxisRange,
    BlockConfig,
    CameraConfig,
    DrivesConfig,
    FilterConfig,
    FirmwareConfig,
    GripperConfig,
    JointLimit,
    KinematicsConfig,
    MappingConfig,
    MediaPipeConfig,
    PowerConfig,
    SerialConfig,
    SpringConfig,
    SpringsConfig,
    default_joints,
)
from host.config.validation import validate_config

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


def _as_bool(value: Any, name: str) -> bool:
    """Ścisłe parsowanie wartości logicznej (``"false"`` w cudzysłowie nie jest ``True``)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "yes", "on", "1", "tak"):
            return True
        if low in ("false", "no", "off", "0", "nie"):
            return False
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError(f"Pole '{name}' musi być wartością logiczną true/false (jest {value!r}).")


def _as_int(value: Any, name: str) -> int:
    """Ścisłe parsowanie liczby całkowitej (``1.5`` nie jest po cichu obcinane do ``1``)."""
    if isinstance(value, bool):
        raise ValueError(f"Pole '{name}' musi być liczbą całkowitą (jest {value!r}).")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip(), 0)
        except ValueError:
            pass
    raise ValueError(f"Pole '{name}' musi być liczbą całkowitą (jest {value!r}).")


def _parse_joint(item: Any, idx: int) -> JointLimit:
    if not isinstance(item, dict):
        raise ValueError(f"Element joints[{idx}] musi być słownikiem.")
    missing = [k for k in ("channel", "name", "min", "max", "rest") if k not in item]
    if missing:
        raise ValueError(f"Element joints[{idx}] nie ma pól: {', '.join(missing)}.")
    try:
        return JointLimit(
            channel=_as_int(item["channel"], f"joints[{idx}].channel"),
            name=str(item["name"]),
            min_deg=float(item["min"]),
            max_deg=float(item["max"]),
            rest_deg=float(item["rest"]),
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Nieprawidłowy element joints[{idx}]: {exc}") from exc


def _parse_pair(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"Pole '{name}' musi być 2-elementową listą [a, b].")
    return (float(value[0]), float(value[1]))


def _parse_axis(raw: dict[str, Any], default: AxisRange, name: str) -> AxisRange:
    sec = raw.get(name)
    if sec is None:
        return default
    if not isinstance(sec, dict):
        raise ValueError(f"Sekcja mapping.{name} musi być słownikiem.")
    src = _parse_pair(sec.get("src", default.src), f"mapping.{name}.src")
    dst = _parse_pair(sec.get("dst", default.dst), f"mapping.{name}.dst")
    return AxisRange(src=src, dst=dst)


def _parse_gripper(raw: dict[str, Any]) -> GripperConfig:
    raw_g = raw.get("gripper") or {}
    g_def = GripperConfig()
    return GripperConfig(
        w_min=float(raw_g.get("w_min", g_def.w_min)),
        w_max=float(raw_g.get("w_max", g_def.w_max)),
        w_center=float(raw_g.get("w_center", g_def.w_center)),
        mm_per_deg=float(raw_g.get("mm_per_deg", g_def.mm_per_deg)),
        direction=_as_int(raw_g.get("direction", g_def.direction), "gripper.direction"),
        hold_frames=_as_int(raw_g.get("hold_frames", g_def.hold_frames), "gripper.hold_frames"),
        open_mm=float(raw_g.get("open_mm", g_def.open_mm)),
        close_mm=float(raw_g.get("close_mm", g_def.close_mm)),
    )


def _parse_mapping(raw: dict[str, Any]) -> MappingConfig:
    raw_m = raw.get("mapping") or {}
    m_def = MappingConfig()
    return MappingConfig(
        base_x=_parse_axis(raw_m, m_def.base_x, "base_x"),
        shoulder_y=_parse_axis(raw_m, m_def.shoulder_y, "shoulder_y"),
        elbow_scale=_parse_axis(raw_m, m_def.elbow_scale, "elbow_scale"),
        wrist_pitch=_parse_axis(raw_m, m_def.wrist_pitch, "wrist_pitch"),
        wrist_roll=_parse_axis(raw_m, m_def.wrist_roll, "wrist_roll"),
    )


def _parse_filter(raw: dict[str, Any]) -> FilterConfig:
    raw_f = raw.get("filter") or {}
    f_def = FilterConfig()
    return FilterConfig(
        ema_alpha=float(raw_f.get("ema_alpha", f_def.ema_alpha)),
        deadband_deg=float(raw_f.get("deadband_deg", f_def.deadband_deg)),
        filter_gripper=_as_bool(raw_f.get("filter_gripper", f_def.filter_gripper), "filter.filter_gripper"),
        reset_after_lost_s=float(raw_f.get("reset_after_lost_s", f_def.reset_after_lost_s)),
        kind=str(raw_f.get("kind", f_def.kind)),
        min_cutoff_hz=float(raw_f.get("min_cutoff_hz", f_def.min_cutoff_hz)),
        beta=float(raw_f.get("beta", f_def.beta)),
        kalman_noise_deg=float(raw_f.get("kalman_noise_deg", f_def.kalman_noise_deg)),
        kalman_accel_deg_s2=float(raw_f.get("kalman_accel_deg_s2", f_def.kalman_accel_deg_s2)),
        adaptive_deadband=_as_bool(
            raw_f.get("adaptive_deadband", f_def.adaptive_deadband), "filter.adaptive_deadband"
        ),
        max_deadband_deg=float(raw_f.get("max_deadband_deg", f_def.max_deadband_deg)),
        recover_deg_s=float(raw_f.get("recover_deg_s", f_def.recover_deg_s)),
    )


def _parse_camera(raw: dict[str, Any]) -> CameraConfig:
    raw_c = raw.get("camera") or {}
    c_def = CameraConfig()
    return CameraConfig(
        index=_as_int(raw_c.get("index", c_def.index), "camera.index"),
        width=_as_int(raw_c.get("width", c_def.width), "camera.width"),
        height=_as_int(raw_c.get("height", c_def.height), "camera.height"),
        fps=_as_int(raw_c.get("fps", c_def.fps), "camera.fps"),
        flip_horizontal=_as_bool(
            raw_c.get("flip_horizontal", c_def.flip_horizontal), "camera.flip_horizontal"
        ),
    )


def _parse_mediapipe(raw: dict[str, Any]) -> MediaPipeConfig:
    raw_mp = raw.get("mediapipe") or {}
    mp_def = MediaPipeConfig()
    return MediaPipeConfig(
        model_path=str(raw_mp.get("model_path", mp_def.model_path)),
        min_detection_confidence=float(
            raw_mp.get("min_detection_confidence", mp_def.min_detection_confidence)
        ),
        min_presence_confidence=float(raw_mp.get("min_presence_confidence", mp_def.min_presence_confidence)),
        min_tracking_confidence=float(raw_mp.get("min_tracking_confidence", mp_def.min_tracking_confidence)),
    )


def _parse_serial(raw: dict[str, Any]) -> SerialConfig:
    raw_s = raw.get("serial") or {}
    s_def = SerialConfig()
    port_val = raw_s.get("port", s_def.port)
    return SerialConfig(
        precise_angles=_as_bool(raw_s.get("precise_angles", False), "serial.precise_angles"),
        numbered_commands=_as_bool(
            raw_s.get("numbered_commands", s_def.numbered_commands), "serial.numbered_commands"
        ),
        port=None if port_val is None else str(port_val),
        baudrate=_as_int(raw_s.get("baudrate", s_def.baudrate), "serial.baudrate"),
        send_hz=float(raw_s.get("send_hz", s_def.send_hz)),
        watchdog_ms=_as_int(raw_s.get("watchdog_ms", s_def.watchdog_ms), "serial.watchdog_ms"),
    )


def _parse_kinematics(raw: dict[str, Any]) -> KinematicsConfig:
    raw_k = raw.get("kinematics") or {}
    k_def = KinematicsConfig()
    return KinematicsConfig(
        l1_mm=float(raw_k.get("l1_mm", k_def.l1_mm)),
        l2_mm=float(raw_k.get("l2_mm", k_def.l2_mm)),
        z_shoulder_mm=float(raw_k.get("z_shoulder_mm", k_def.z_shoulder_mm)),
        z_base_mm=float(raw_k.get("z_base_mm", k_def.z_base_mm)),
        simulation_ramp_s=float(raw_k.get("simulation_ramp_s", k_def.simulation_ramp_s)),
        l_tool_mm=float(raw_k.get("l_tool_mm", k_def.l_tool_mm)),
        r_range_mm=_parse_pair(raw_k.get("r_range_mm", k_def.r_range_mm), "kinematics.r_range_mm"),
        z_range_mm=_parse_pair(raw_k.get("z_range_mm", k_def.z_range_mm), "kinematics.z_range_mm"),
        elbow_up=_as_bool(raw_k.get("elbow_up", k_def.elbow_up), "kinematics.elbow_up"),
        keep_gripper_level=_as_bool(
            raw_k.get("keep_gripper_level", k_def.keep_gripper_level), "kinematics.keep_gripper_level"
        ),
        level_pitch_deg=float(raw_k.get("level_pitch_deg", k_def.level_pitch_deg)),
        shoulder_zero_deg=float(raw_k.get("shoulder_zero_deg", k_def.shoulder_zero_deg)),
        shoulder_sign=_as_int(raw_k.get("shoulder_sign", k_def.shoulder_sign), "kinematics.shoulder_sign"),
        elbow_zero_deg=float(raw_k.get("elbow_zero_deg", k_def.elbow_zero_deg)),
        elbow_sign=_as_int(raw_k.get("elbow_sign", k_def.elbow_sign), "kinematics.elbow_sign"),
        wrist_zero_deg=float(raw_k.get("wrist_zero_deg", k_def.wrist_zero_deg)),
        wrist_sign=_as_int(raw_k.get("wrist_sign", k_def.wrist_sign), "kinematics.wrist_sign"),
    )


def _parse_firmware(raw: dict[str, Any]) -> FirmwareConfig:
    raw_fw = raw.get("firmware") or {}
    fw_def = FirmwareConfig()
    raw_speeds = raw_fw.get("max_speed_deg_s", fw_def.max_speed_deg_s)
    raw_pmin = raw_fw.get("pulse_min_us", fw_def.pulse_min_us)
    raw_pmax = raw_fw.get("pulse_max_us", fw_def.pulse_max_us)
    if not isinstance(raw_speeds, (list, tuple)):
        raise ValueError("firmware.max_speed_deg_s musi być listą.")
    if not isinstance(raw_pmin, (list, tuple)) or not isinstance(raw_pmax, (list, tuple)):
        raise ValueError("firmware.pulse_min_us i pulse_max_us muszą być listami.")
    return FirmwareConfig(
        motorino_oe_pin=_as_int(
            raw_fw.get("motorino_oe_pin", fw_def.motorino_oe_pin), "firmware.motorino_oe_pin"
        ),
        pca9685_addr=_as_int(raw_fw.get("pca9685_addr", fw_def.pca9685_addr), "firmware.pca9685_addr"),
        fsr_pin=_as_int(raw_fw.get("fsr_pin", fw_def.fsr_pin), "firmware.fsr_pin"),
        startup_delay_ms=_as_int(
            raw_fw.get("startup_delay_ms", fw_def.startup_delay_ms), "firmware.startup_delay_ms"
        ),
        loop_dt_ms=_as_int(raw_fw.get("loop_dt_ms", fw_def.loop_dt_ms), "firmware.loop_dt_ms"),
        max_speed_deg_s=tuple(float(v) for v in raw_speeds),
        pulse_min_us=tuple(int(v) for v in raw_pmin),
        pulse_max_us=tuple(int(v) for v in raw_pmax),
        fsr_threshold=_as_int(raw_fw.get("fsr_threshold", fw_def.fsr_threshold), "firmware.fsr_threshold"),
        fsr_release=_as_int(raw_fw.get("fsr_release", fw_def.fsr_release), "firmware.fsr_release"),
        fsr_open_margin_deg=float(raw_fw.get("fsr_open_margin_deg", fw_def.fsr_open_margin_deg)),
    )


def _parse_power(raw: dict[str, Any]) -> PowerConfig:
    raw_p = raw.get("power") or {}
    p_def = PowerConfig()
    if not isinstance(raw_p, dict):
        raise ValueError("Sekcja 'power' musi być mapowaniem.")
    unknown = set(raw_p) - {f.name for f in fields(PowerConfig)}
    if unknown:
        raise ValueError(f"Nieznane pola power: {', '.join(sorted(map(str, unknown)))}.")
    return PowerConfig(
        supply=str(raw_p.get("supply", p_def.supply)),
        voltage_v=float(raw_p.get("voltage_v", p_def.voltage_v)),
        supply_a=float(raw_p.get("supply_a", p_def.supply_a)),
        switch_a=float(raw_p.get("switch_a", p_def.switch_a)),
        driver_a=float(raw_p.get("driver_a", p_def.driver_a)),
    )


def _parse_springs(raw: dict[str, Any]) -> SpringsConfig:
    section = raw.get("springs") or {}
    if not isinstance(section, dict):
        raise ValueError("Sekcja 'springs' musi być mapowaniem.")
    unknown = set(section) - {"measured", "a", "b"}
    if unknown:
        raise ValueError(f"Nieznane pola springs: {', '.join(sorted(map(str, unknown)))}.")
    measured = section.get("measured", False)
    if not isinstance(measured, bool):
        raise ValueError("springs.measured musi mieć wartość true lub false.")
    parsed = {}
    for side in ("a", "b"):
        values = section.get(side) or {}
        names = {f.name for f in fields(SpringConfig)}
        if not isinstance(values, dict) or set(values) - names:
            raise ValueError(f"springs.{side}: dozwolone pola to {', '.join(sorted(names))}.")
        try:
            parsed[side] = SpringConfig(
                **{
                    name: tuple(float(v) for v in value) if name in ("arm_mm", "bracket_mm") else float(value)
                    for name, value in values.items()
                }
            )
        except TypeError as exc:
            raise ValueError(f"springs.{side}: podaj liczby, a zaczepy jako dwie liczby.") from exc
    return SpringsConfig(**parsed, measured=measured)


def _parse_drives(raw: dict[str, Any]) -> DrivesConfig:
    section = raw.get("drives") or {}
    names = {f.name for f in fields(DrivesConfig)}
    if not isinstance(section, dict) or set(section) - names:
        raise ValueError(f"drives: dozwolone pola to {', '.join(sorted(names))}.")
    values = dict(section)
    measured = values.pop("measured", False)
    if not isinstance(measured, bool):
        raise ValueError("drives.measured musi mieć wartość true lub false.")
    try:
        return DrivesConfig(**{k: tuple(float(x) for x in v) for k, v in values.items()}, measured=measured)
    except TypeError as exc:
        raise ValueError("drives: podaj listy liczb dla osi 0–4.") from exc


def _parse_block(raw: dict[str, Any]) -> BlockConfig:
    section = raw.get("block") or {}
    names = {f.name for f in fields(BlockConfig)}
    if not isinstance(section, dict) or set(section) - names:
        raise ValueError(f"block: dozwolone pola to {', '.join(sorted(names))}.")
    try:
        return BlockConfig(**{name: float(value) for name, value in section.items()})
    except (TypeError, ValueError) as exc:
        raise ValueError("block: podaj wymiary w mm i masę w gramach.") from exc


def _parse_masses(raw: dict[str, Any]) -> dict[str, float]:
    section = raw.get("masses") or {}
    if not isinstance(section, dict):
        raise ValueError("Sekcja 'masses' musi być mapowaniem.")
    try:
        return {str(name): float(mass) for name, mass in section.items()}
    except TypeError as exc:
        raise ValueError("masses: podaj masę w gramach.") from exc


def load_config(path: str | Path | None = None) -> AppConfig:
    """Wczytuje i waliduje konfigurację z pliku YAML."""
    cfg_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    if not isinstance(raw, dict):
        raise ValueError(f"Plik konfiguracji {cfg_path} musi zawierać mapowanie YAML.")

    raw_joints = raw.get("joints")
    if raw_joints is None:
        joints = default_joints()
    else:
        if not isinstance(raw_joints, list):
            raise ValueError("Sekcja 'joints' musi być listą.")
        joints = tuple(_parse_joint(item, i) for i, item in enumerate(raw_joints))

    gripper = _parse_gripper(raw)
    mapping = _parse_mapping(raw)
    flt = _parse_filter(raw)
    camera = _parse_camera(raw)
    mediapipe = _parse_mediapipe(raw)
    serial = _parse_serial(raw)
    kinematics = _parse_kinematics(raw)
    firmware = _parse_firmware(raw)

    cfg = AppConfig(
        joints=joints,
        gripper=gripper,
        mapping=mapping,
        filter=flt,
        camera=camera,
        mediapipe=mediapipe,
        serial=serial,
        kinematics=kinematics,
        firmware=firmware,
        power=_parse_power(raw),
        springs=_parse_springs(raw),
        drives=_parse_drives(raw),
        masses=_parse_masses(raw),
        block=_parse_block(raw),
    )
    validate_config(cfg)
    return cfg

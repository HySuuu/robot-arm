"""Ładowanie i walidacja konfiguracji z host/config.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

NUM_JOINTS = 6
DEFAULT_CONFIG_PATH = Path(__file__).resolve().with_name("config.yaml")


@dataclass(frozen=True)
class JointLimit:
    channel: int
    name: str
    min_deg: float
    max_deg: float
    rest_deg: float

    def clamp(self, angle: float) -> float:
        return max(self.min_deg, min(self.max_deg, float(angle)))


@dataclass(frozen=True)
class GripperConfig:
    w_min: float = 5.0
    w_max: float = 90.0
    w_center: float = 47.5
    mm_per_deg: float = 0.5236
    direction: int = 1
    hold_frames: int = 5
    open_mm: float = 90.0
    close_mm: float = 5.0


@dataclass(frozen=True)
class AxisRange:
    src: tuple[float, float]
    dst: tuple[float, float]


@dataclass(frozen=True)
class MappingConfig:
    base_x: AxisRange = field(
        default_factory=lambda: AxisRange(src=(0.15, 0.85), dst=(180.0, 0.0))
    )
    shoulder_y: AxisRange = field(
        default_factory=lambda: AxisRange(src=(0.20, 0.85), dst=(130.0, 25.0))
    )
    elbow_scale: AxisRange = field(
        default_factory=lambda: AxisRange(src=(0.08, 0.25), dst=(30.0, 120.0))
    )
    wrist_pitch: AxisRange = field(
        default_factory=lambda: AxisRange(src=(-45.0, 45.0), dst=(45.0, 135.0))
    )
    wrist_roll: AxisRange = field(
        default_factory=lambda: AxisRange(src=(-60.0, 60.0), dst=(30.0, 150.0))
    )


@dataclass(frozen=True)
class FilterConfig:
    ema_alpha: float = 0.3
    deadband_deg: float = 1.0
    filter_gripper: bool = False
    reset_after_lost_s: float = 0.5


@dataclass(frozen=True)
class CameraConfig:
    index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30
    flip_horizontal: bool = True


@dataclass(frozen=True)
class MediaPipeConfig:
    model_path: str = "models/hand_landmarker.task"
    min_detection_confidence: float = 0.6
    min_presence_confidence: float = 0.6
    min_tracking_confidence: float = 0.6


@dataclass(frozen=True)
class SerialConfig:
    port: str | None = None
    baudrate: int = 115200
    send_hz: float = 30.0
    watchdog_ms: int = 500


@dataclass(frozen=True)
class KinematicsConfig:
    l1_mm: float = 140.0
    l2_mm: float = 120.0
    z_shoulder_mm: float = 30.0


def default_joints() -> tuple[JointLimit, ...]:
    return (
        JointLimit(0, "podstawa", 0.0, 180.0, 90.0),
        JointLimit(1, "bark", 15.0, 150.0, 75.0),
        JointLimit(2, "lokiec", 0.0, 135.0, 110.0),
        JointLimit(3, "nadgarstek", 0.0, 180.0, 90.0),
        JointLimit(4, "obrot", 0.0, 180.0, 90.0),
        JointLimit(5, "chwytak", 9.0, 171.0, 90.0),
    )


@dataclass(frozen=True)
class AppConfig:
    joints: tuple[JointLimit, ...] = field(default_factory=default_joints)
    gripper: GripperConfig = field(default_factory=GripperConfig)
    mapping: MappingConfig = field(default_factory=MappingConfig)
    filter: FilterConfig = field(default_factory=FilterConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    mediapipe: MediaPipeConfig = field(default_factory=MediaPipeConfig)
    serial: SerialConfig = field(default_factory=SerialConfig)
    kinematics: KinematicsConfig = field(default_factory=KinematicsConfig)

    @property
    def joint_limits(self) -> list[tuple[float, float]]:
        return [(j.min_deg, j.max_deg) for j in self.joints]

    @property
    def rest_angles(self) -> list[float]:
        return [j.rest_deg for j in self.joints]

    def clamp_angles(self, angles: list[float] | tuple[float, ...]) -> list[float]:
        if len(angles) != NUM_JOINTS:
            raise ValueError(f"Oczekiwano {NUM_JOINTS} kątów, otrzymano {len(angles)}.")
        return [j.clamp(a) for j, a in zip(self.joints, angles)]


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


def _validate_config(cfg: AppConfig) -> None:
    if len(cfg.joints) != NUM_JOINTS:
        raise ValueError(f"Wymagane jest dokładnie {NUM_JOINTS} przegubów (jest {len(cfg.joints)}).")
    for expected_ch, j in enumerate(cfg.joints):
        if j.channel != expected_ch:
            raise ValueError(
                f"Przegub na indeksie {expected_ch} ma nieprawidłowy kanał {j.channel}."
            )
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
    if not (g.w_min <= g.close_mm <= g.w_max and g.w_min <= g.open_mm <= g.w_max):
        raise ValueError("gripper.open_mm i gripper.close_mm muszą mieścić się w [w_min, w_max].")

    f = cfg.filter
    if not (0.0 < f.ema_alpha <= 1.0):
        raise ValueError(f"filter.ema_alpha musi należeć do przedziału (0, 1] (jest {f.ema_alpha}).")
    if f.deadband_deg < 0.0:
        raise ValueError(f"filter.deadband_deg nie może być ujemne (jest {f.deadband_deg}).")
    if f.reset_after_lost_s < 0.0:
        raise ValueError("filter.reset_after_lost_s nie może być ujemne.")

    if cfg.serial.baudrate <= 0 or cfg.serial.send_hz <= 0 or cfg.serial.watchdog_ms <= 0:
        raise ValueError("Parametry serial (baudrate, send_hz, watchdog_ms) muszą być dodatnie.")
    if cfg.kinematics.l1_mm <= 0 or cfg.kinematics.l2_mm <= 0:
        raise ValueError("Długości członów kinematics.l1_mm i l2_mm muszą być dodatnie.")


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
        joints = tuple(
            JointLimit(
                channel=int(item["channel"]),
                name=str(item["name"]),
                min_deg=float(item["min"]),
                max_deg=float(item["max"]),
                rest_deg=float(item["rest"]),
            )
            for item in raw_joints
        )

    raw_g = raw.get("gripper") or {}
    g_def = GripperConfig()
    gripper = GripperConfig(
        w_min=float(raw_g.get("w_min", g_def.w_min)),
        w_max=float(raw_g.get("w_max", g_def.w_max)),
        w_center=float(raw_g.get("w_center", g_def.w_center)),
        mm_per_deg=float(raw_g.get("mm_per_deg", g_def.mm_per_deg)),
        direction=int(raw_g.get("direction", g_def.direction)),
        hold_frames=int(raw_g.get("hold_frames", g_def.hold_frames)),
        open_mm=float(raw_g.get("open_mm", g_def.open_mm)),
        close_mm=float(raw_g.get("close_mm", g_def.close_mm)),
    )

    raw_m = raw.get("mapping") or {}
    m_def = MappingConfig()
    mapping = MappingConfig(
        base_x=_parse_axis(raw_m, m_def.base_x, "base_x"),
        shoulder_y=_parse_axis(raw_m, m_def.shoulder_y, "shoulder_y"),
        elbow_scale=_parse_axis(raw_m, m_def.elbow_scale, "elbow_scale"),
        wrist_pitch=_parse_axis(raw_m, m_def.wrist_pitch, "wrist_pitch"),
        wrist_roll=_parse_axis(raw_m, m_def.wrist_roll, "wrist_roll"),
    )

    raw_f = raw.get("filter") or {}
    f_def = FilterConfig()
    flt = FilterConfig(
        ema_alpha=float(raw_f.get("ema_alpha", f_def.ema_alpha)),
        deadband_deg=float(raw_f.get("deadband_deg", f_def.deadband_deg)),
        filter_gripper=bool(raw_f.get("filter_gripper", f_def.filter_gripper)),
        reset_after_lost_s=float(raw_f.get("reset_after_lost_s", f_def.reset_after_lost_s)),
    )

    raw_c = raw.get("camera") or {}
    c_def = CameraConfig()
    camera = CameraConfig(
        index=int(raw_c.get("index", c_def.index)),
        width=int(raw_c.get("width", c_def.width)),
        height=int(raw_c.get("height", c_def.height)),
        fps=int(raw_c.get("fps", c_def.fps)),
        flip_horizontal=bool(raw_c.get("flip_horizontal", c_def.flip_horizontal)),
    )

    raw_mp = raw.get("mediapipe") or {}
    mp_def = MediaPipeConfig()
    mediapipe = MediaPipeConfig(
        model_path=str(raw_mp.get("model_path", mp_def.model_path)),
        min_detection_confidence=float(
            raw_mp.get("min_detection_confidence", mp_def.min_detection_confidence)
        ),
        min_presence_confidence=float(
            raw_mp.get("min_presence_confidence", mp_def.min_presence_confidence)
        ),
        min_tracking_confidence=float(
            raw_mp.get("min_tracking_confidence", mp_def.min_tracking_confidence)
        ),
    )

    raw_s = raw.get("serial") or {}
    s_def = SerialConfig()
    port_val = raw_s.get("port", s_def.port)
    serial = SerialConfig(
        port=None if port_val is None else str(port_val),
        baudrate=int(raw_s.get("baudrate", s_def.baudrate)),
        send_hz=float(raw_s.get("send_hz", s_def.send_hz)),
        watchdog_ms=int(raw_s.get("watchdog_ms", s_def.watchdog_ms)),
    )

    raw_k = raw.get("kinematics") or {}
    k_def = KinematicsConfig()
    kinematics = KinematicsConfig(
        l1_mm=float(raw_k.get("l1_mm", k_def.l1_mm)),
        l2_mm=float(raw_k.get("l2_mm", k_def.l2_mm)),
        z_shoulder_mm=float(raw_k.get("z_shoulder_mm", k_def.z_shoulder_mm)),
    )

    cfg = AppConfig(
        joints=joints,
        gripper=gripper,
        mapping=mapping,
        filter=flt,
        camera=camera,
        mediapipe=mediapipe,
        serial=serial,
        kinematics=kinematics,
    )
    _validate_config(cfg)
    return cfg

"""Typy ustawień i wartości domyślne."""

from __future__ import annotations

from dataclasses import dataclass, field

from host.config.tools import JENGA, ToolProfile

NUM_JOINTS = 6
ARM_MM = 200.0
FOREARM_MM = 180.0
MOUNT_MM = 76.85
JAW_MM = 102.0
TOOL_MM = MOUNT_MM + JAW_MM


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
    base_x: AxisRange = field(default_factory=lambda: AxisRange(src=(0.15, 0.85), dst=(180.0, 0.0)))
    shoulder_y: AxisRange = field(default_factory=lambda: AxisRange(src=(0.20, 0.85), dst=(130.0, 25.0)))
    elbow_scale: AxisRange = field(default_factory=lambda: AxisRange(src=(0.08, 0.25), dst=(120.0, 30.0)))
    wrist_pitch: AxisRange = field(default_factory=lambda: AxisRange(src=(-45.0, 45.0), dst=(45.0, 135.0)))
    wrist_roll: AxisRange = field(default_factory=lambda: AxisRange(src=(-60.0, 60.0), dst=(30.0, 150.0)))


@dataclass(frozen=True)
class FilterConfig:
    ema_alpha: float = 0.3
    deadband_deg: float = 1.0
    filter_gripper: bool = False
    reset_after_lost_s: float = 0.5
    kind: str = "ema"  # ema | one_euro | kalman
    min_cutoff_hz: float = 1.0  # One Euro: pasmo w spoczynku
    beta: float = 0.02  # One Euro: wzrost pasma [Hz] na każdy °/s
    kalman_noise_deg: float = 1.0  # odchylenie pomiaru kąta
    kalman_accel_deg_s2: float = 100.0  # odchylenie przyspieszenia dłoni
    adaptive_deadband: bool = False
    max_deadband_deg: float = 4.0  # górna granica martwej strefy adaptacyjnej
    recover_deg_s: float = 60.0  # dojazd do dłoni po przerwie, 0 = wyłączony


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
    precise_angles: bool = False
    numbered_commands: bool = True


@dataclass(frozen=True)
class KinematicsConfig:
    l1_mm: float = ARM_MM
    l2_mm: float = FOREARM_MM
    z_shoulder_mm: float = 30.0
    z_base_mm: float = 116.15  # płyta 7 mm + 109,15 mm z CAD
    l_tool_mm: float = TOOL_MM
    r_range_mm: tuple[float, float] = (160.0, 310.0)
    z_range_mm: tuple[float, float] = (40.0, 240.0)
    elbow_up: bool = True
    keep_gripper_level: bool = True
    level_pitch_deg: float = 0.0
    shoulder_zero_deg: float = 0.0
    shoulder_sign: int = 1
    elbow_zero_deg: float = 0.0
    elbow_sign: int = -1
    wrist_zero_deg: float = 90.0
    wrist_sign: int = 1
    simulation_ramp_s: float = 0.3


@dataclass(frozen=True)
class PowerConfig:
    """Catalogue ratings of the servo supply path. They are not measurements."""

    supply: str = "Mean Well LRS-100-5"
    voltage_v: float = 5.0
    supply_a: float = 18.0
    switch_a: float = 20.0
    driver_a: float = 6.0

    @property
    def weakest(self) -> tuple[str, float]:
        """Name and rating of the element that limits the shared 5 V path."""
        path = (
            ("zacisk Motorino", self.driver_a),
            ("zasilacz", self.supply_a),
            ("wyłącznik", self.switch_a),
        )
        return min(path, key=lambda item: item[1])


@dataclass(frozen=True)
class SpringConfig:
    """Jedna sprężyna barku. Zaczepy względem osi barku: wzdłuż i w poprzek ramienia oraz X, Z."""

    free_mm: float = 79.2
    force_n: float = 1.86
    rate_n_mm: float = 0.1
    arm_mm: tuple[float, float] = (125.0, 0.0)
    bracket_mm: tuple[float, float] = (-15.0, 34.0)


@dataclass(frozen=True)
class SpringsConfig:
    """Sprężyny przy wspornikach A i B. Wartości domyślne są założeniem, nie pomiarem."""

    a: SpringConfig = field(default_factory=SpringConfig)
    b: SpringConfig = field(default_factory=SpringConfig)
    measured: bool = False

    @property
    def source(self) -> str:
        return "pomiar" if self.measured else "model, bez pomiaru"


@dataclass(frozen=True)
class DrivesConfig:
    """Napędy osi 0–4 na wale wyjściowym. Założenia, nie dane producenta ani pomiar."""

    armature_kg_m2: tuple[float, ...] = (0.028, 0.028, 0.028, 0.028, 0.002)
    coulomb_nm: tuple[float, ...] = (0.05, 0.05, 0.05, 0.05, 0.01)
    viscous_nm_s: tuple[float, ...] = (0.02, 0.02, 0.02, 0.02, 0.005)
    backlash_deg: tuple[float, ...] = (0.5, 0.5, 0.5, 0.5, 1.0)
    measured: bool = False


@dataclass(frozen=True)
class FirmwareConfig:
    motorino_oe_pin: int = 7
    pca9685_addr: int = 0x40
    fsr_pin: int = 0
    startup_delay_ms: int = 400
    loop_dt_ms: int = 10
    max_speed_deg_s: tuple[float, ...] = (120.0, 90.0, 100.0, 140.0, 180.0, 180.0)
    pulse_min_us: tuple[int, ...] = (500, 500, 500, 500, 500, 500)
    pulse_max_us: tuple[int, ...] = (2500, 2500, 2500, 2500, 2500, 2500)
    fsr_threshold: int = 250
    fsr_release: int = 150
    fsr_open_margin_deg: float = 2.0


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
class BlockConfig:
    """Klocek wieży. Trzy klocki obok siebie muszą dać długość czwartego, bo warstwy leżą na krzyż."""

    length_mm: float = 75.0
    width_mm: float = 25.0
    height_mm: float = 15.0
    mass_g: float = 18.0
    gap_mm: float = 0.0  # odstęp między klockami jednej warstwy

    @property
    def size(self) -> tuple[float, float, float]:
        return self.length_mm, self.width_mm, self.height_mm


BLOCK = BlockConfig()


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
    firmware: FirmwareConfig = field(default_factory=FirmwareConfig)
    power: PowerConfig = field(default_factory=PowerConfig)
    springs: SpringsConfig = field(default_factory=SpringsConfig)
    drives: DrivesConfig = field(default_factory=DrivesConfig)
    masses: dict[str, float] = field(default_factory=dict, hash=False)
    block: BlockConfig = BLOCK
    tool: ToolProfile = JENGA  # zmienia go equip() z host.config.fitting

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

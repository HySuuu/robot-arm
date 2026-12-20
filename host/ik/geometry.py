"""Kinematyka prosta i odwrotna (IK) 2D dla barku, łokcia i nadgarstka (Etap 2).

Geometria zgodna ze złożeniem w hardware/cad/ramie_robota.scad:
- oś barku na wysokości ``z_base_mm`` (~109 mm nad stołem),
- ramię ``L1 = 200 mm``, kąt ``theta1`` = elewacja od poziomu w górę (+Z),
- przedramię ``L2 = 180 mm``, kąt ``theta2`` = zgięcie względem przedłużenia ramienia
  (układ elbow-up: ``theta2 <= 0``),
- nadgarstek ``theta3``: łączny kąt pochylenia chwytaka ``phi = theta1 + theta2 + theta3``.
  Aby utrzymać chwytak poziomo (``phi = 0°``): ``theta3 = -(theta1 + theta2)``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from host.config import KinematicsConfig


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

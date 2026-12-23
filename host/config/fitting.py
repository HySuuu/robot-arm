"""Konfiguracja z wybranym narzędziem i przeliczanie osi 6 na rozwarcie."""

from dataclasses import replace
import math

from host.config.models import AppConfig
from host.config.tools import FINGER_DEG, FINGER_GAP, FINGER_MM, ToolProfile


def equip(cfg: AppConfig, tool: ToolProfile) -> AppConfig:
    """Konfiguracja z innym narzędziem. Długość narzędzia w kinematyce pochodzi z TCP."""
    return replace(cfg, tool=tool, kinematics=replace(cfg.kinematics, l_tool_mm=tool.offset[0]))


def finger_angle(cfg: AppConfig, servo_deg: float) -> float:
    """Kąt palców chwytaka adaptacyjnego. Liniowa zależność od osi 6 to założenie do pomiaru."""
    joint = cfg.joints[5]
    ratio = (servo_deg - joint.min_deg) / (joint.max_deg - joint.min_deg)
    return FINGER_DEG * min(1.0, max(0.0, ratio))


def opening(cfg: AppConfig, servo_deg: float) -> float:
    """Rozwarcie [mm] dla kąta osi 6."""
    if cfg.tool.kind == "adaptacyjny":
        return FINGER_GAP + 2 * FINGER_MM * math.sin(math.radians(finger_angle(cfg, servo_deg)))
    g = cfg.gripper
    return min(g.w_max, max(g.w_min, g.w_center + (servo_deg - 90) * g.mm_per_deg * g.direction))


def servo(cfg: AppConfig, width_mm: float) -> float:
    """Kąt osi 6 dla rozwarcia. Rozwarcie spoza zakresu zgłasza ValueError."""
    g = cfg.gripper
    low, high = (g.w_min, g.w_max) if cfg.tool.kind == "jenga" else cfg.tool.opening_mm
    if not low <= width_mm <= high:
        raise ValueError("Rozwarcie poza zakresem")
    if cfg.tool.kind == "adaptacyjny":
        angle = math.degrees(math.asin((width_mm - FINGER_GAP) / (2 * FINGER_MM)))
        joint = cfg.joints[5]
        return joint.min_deg + min(1.0, angle / FINGER_DEG) * (joint.max_deg - joint.min_deg)
    return 90 + (width_mm - g.w_center) / (g.direction * g.mm_per_deg)


def grip_rate(cfg: AppConfig) -> float:
    """Największe przesunięcie punktu szczęk lub palców na 1° osi 6 [mm]."""
    if cfg.tool.kind == "adaptacyjny":
        joint = cfg.joints[5]
        # Stopka wystaje poza oś palca, stąd zapas 10 mm do promienia.
        return math.radians(FINGER_DEG / (joint.max_deg - joint.min_deg)) * (FINGER_MM + 10)
    return cfg.gripper.mm_per_deg

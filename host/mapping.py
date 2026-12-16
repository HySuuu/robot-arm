"""Mapowanie 21 punktów dłoni (MediaPipe) na kąty 6 serw ramienia (Etap 1)."""

from __future__ import annotations

import math

import numpy as np

from host.config import AppConfig, GripperConfig, MappingConfig

# Wartości domyślne pochodzą z GripperConfig (jedno źródło prawdy z host/config.yaml)
_GRIP_DEFAULTS = GripperConfig()
W_CENTER = _GRIP_DEFAULTS.w_center
MM_PER_DEG = _GRIP_DEFAULTS.mm_per_deg
GRIP_DIRECTION = _GRIP_DEFAULTS.direction


def lerp_clamped(v: float, src: tuple[float, float], dst: tuple[float, float]) -> float:
    if src[1] == src[0]:
        t = 0.0
    else:
        t = (v - src[0]) / (src[1] - src[0])
    t = max(0.0, min(1.0, t))
    return dst[0] + t * (dst[1] - dst[0])


def hand_scale(lm: np.ndarray) -> float:
    """Odległość nadgarstka (0) od nasady środkowego palca (9) w 2D (0..1)."""
    return max(1e-5, float(np.linalg.norm(lm[9, :2] - lm[0, :2])))


def wrist_pitch_deg(lm: np.ndarray) -> float:
    """Kąt pochylenia dłoni (wektor 0 -> 9 względem pionu; 0° = pionowo w górę)."""
    v = lm[9, :2] - lm[0, :2]
    return math.degrees(math.atan2(float(v[0]), float(-v[1])))


def wrist_roll_deg(lm: np.ndarray) -> float:
    """Kąt obrotu linii knykci (5 -> 17) względem poziomu w ciągłym zakresie [-90°, 90°].

    Normalizacja kierunku wektora (gdy v[0] < 0) eliminuje przeskok przez ±180°
    niezależnie od tego, czy operator pokazuje prawą czy lewą dłoń.
    """
    v = lm[17, :2] - lm[5, :2]
    vx = float(v[0])
    vy = float(v[1])
    if vx < 0.0:
        vx = -vx
        vy = -vy
    return math.degrees(math.atan2(-vy, vx))


class RollTracker:
    """Usuwa nieciągłość kąta obrotu przy ±90° (pionowa linia knykci).

    Linia knykci nie ma zwrotu, więc ``wrist_roll_deg`` jest określony modulo 180°.
    Tracker wybiera spośród ``raw + k·180°`` wartość najbliższą poprzedniej, dzięki czemu
    obrót dłoni przez pion nie powoduje przeskoku serwa z jednego krańca na drugi.
    """

    def __init__(self, limit_deg: float = 180.0) -> None:
        self.limit_deg = float(limit_deg)
        self._prev: float | None = None

    def reset(self) -> None:
        self._prev = None

    def update(self, raw_deg: float) -> float:
        val = float(raw_deg)
        if self._prev is not None:
            val += 180.0 * round((self._prev - val) / 180.0)
            while val > self.limit_deg:
                val -= 180.0
            while val < -self.limit_deg:
                val += 180.0
        self._prev = val
        return val


def fingers_up(lm: np.ndarray) -> list[bool]:
    w = lm[0, :2]
    pairs = ((8, 6), (12, 10), (16, 14), (20, 18))
    return [
        float(np.linalg.norm(lm[t, :2] - w)) > 1.1 * float(np.linalg.norm(lm[p, :2] - w))
        for t, p in pairs
    ]


def gripper_mm_to_deg(
    w_mm: float,
    *,
    direction: int | None = None,
    gripper_cfg: GripperConfig | None = None,
) -> float:
    if gripper_cfg is not None:
        w_min = gripper_cfg.w_min
        w_max = gripper_cfg.w_max
        w_center = gripper_cfg.w_center
        mm_per_deg = gripper_cfg.mm_per_deg
        eff_dir = gripper_cfg.direction if direction is None else direction
    else:
        w_min = _GRIP_DEFAULTS.w_min
        w_max = _GRIP_DEFAULTS.w_max
        w_center = W_CENTER
        mm_per_deg = MM_PER_DEG
        eff_dir = GRIP_DIRECTION if direction is None else direction

    w = min(w_max, max(w_min, float(w_mm)))
    return 90.0 + eff_dir * (w - w_center) / mm_per_deg


def grip_gesture(lm: np.ndarray) -> str | None:
    n = sum(fingers_up(lm))
    if n == 4:
        return "open"
    if n == 0:
        return "close"
    return None


class GripperCmd:
    def __init__(
        self,
        hold: int = 5,
        gripper_cfg: GripperConfig | None = None,
    ) -> None:
        self.gripper_cfg = gripper_cfg
        self.hold = gripper_cfg.hold_frames if gripper_cfg is not None else hold
        self.cand: str | None = None
        self.n = 0
        self.state = "open"

    @classmethod
    def from_config(cls, gripper_cfg: GripperConfig) -> GripperCmd:
        return cls(hold=gripper_cfg.hold_frames, gripper_cfg=gripper_cfg)

    def reset(self) -> None:
        self.cand = None
        self.n = 0
        self.state = "open"

    def reset_candidate(self) -> None:
        """Zeruje licznik kolejnych klatek gestu (np. gdy dłoń zniknęła z kadru)."""
        self.cand = None
        self.n = 0

    def update(self, g: str | None) -> tuple[int, float]:
        if g == self.cand:
            self.n += 1
        else:
            self.cand, self.n = g, 1
        if g and self.n >= self.hold:
            self.state = g
        if self.gripper_cfg is not None:
            target_mm = (
                self.gripper_cfg.open_mm
                if self.state == "open"
                else self.gripper_cfg.close_mm
            )
            deg = gripper_mm_to_deg(target_mm, gripper_cfg=self.gripper_cfg)
        else:
            target_mm = _GRIP_DEFAULTS.open_mm if self.state == "open" else _GRIP_DEFAULTS.close_mm
            deg = gripper_mm_to_deg(target_mm)
        return round(deg), target_mm


def map_hand_to_angles(
    lm: np.ndarray,
    gripper: GripperCmd,
    config: AppConfig | None = None,
    roll_tracker: RollTracker | None = None,
) -> tuple[list[float], float, float]:
    """Etap 1: bezpośrednie mapowanie 6 kanałów (0..5).

    ``roll_tracker`` (opcjonalny) zapewnia ciągłość kąta obrotu między klatkami.
    """
    m: MappingConfig = config.mapping if config is not None else MappingConfig()

    # 0: podstawa (x dłoni: 0.15..0.85 -> 180..0° przy lustrze)
    a0 = lerp_clamped(float(lm[0, 0]), m.base_x.src, m.base_x.dst)
    # 1: bark (y dłoni: wyżej na ekranie = mniejsze y -> większy kąt)
    a1 = lerp_clamped(float(lm[0, 1]), m.shoulder_y.src, m.shoulder_y.dst)
    # 2: łokieć (skala dłoni: większa skala = bliżej kamery -> wysunięcie, czyli MNIEJSZE
    #    zgięcie; konwencja serwa jak w IK: kąt serwa łokcia = zgięcie względem ramienia)
    scale = hand_scale(lm)
    a2 = lerp_clamped(scale, m.elbow_scale.src, m.elbow_scale.dst)
    # 3: nadgarstek pochylenie
    a3 = lerp_clamped(wrist_pitch_deg(lm), m.wrist_pitch.src, m.wrist_pitch.dst)
    # 4: nadgarstek obrót
    roll = wrist_roll_deg(lm)
    if roll_tracker is not None:
        roll = roll_tracker.update(roll)
    a4 = lerp_clamped(roll, m.wrist_roll.src, m.wrist_roll.dst)
    # 5: chwytak
    a5, grip_mm = gripper.update(grip_gesture(lm))

    angles = [a0, a1, a2, a3, a4, float(a5)]
    if config is not None:
        angles = config.clamp_angles(angles)
    return angles, grip_mm, scale

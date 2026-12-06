# mapping.py
import math
import numpy as np

W_CENTER = 47.5
MM_PER_DEG = 0.5236
GRIP_DIRECTION = 1  # ustaw po złożeniu (1 lub -1)


def lerp_clamped(v, src, dst):
    if src[1] == src[0]:
        t = 0.0
    else:
        t = (v - src[0]) / (src[1] - src[0])
    t = max(0.0, min(1.0, t))
    return dst[0] + t * (dst[1] - dst[0])


def hand_scale(lm: np.ndarray) -> float:
    # odległość nadgarstka (0) od nasady środkowego palca (9) w 2D (0..1)
    return max(1e-5, float(np.linalg.norm(lm[9, :2] - lm[0, :2])))


def wrist_pitch_deg(lm: np.ndarray) -> float:
    # 0° = dłoń pionowo; y rośnie w dół
    v = lm[9, :2] - lm[0, :2]
    return math.degrees(math.atan2(v[0], -v[1]))


def wrist_roll_deg(lm: np.ndarray) -> float:
    # linia knykci 5 -> 17
    v = lm[17, :2] - lm[5, :2]
    return math.degrees(math.atan2(-v[1], v[0]))


def fingers_up(lm: np.ndarray):
    w = lm[0, :2]
    pairs = ((8, 6), (12, 10), (16, 14), (20, 18))
    return [
        float(np.linalg.norm(lm[t, :2] - w)) > 1.1 * float(np.linalg.norm(lm[p, :2] - w))
        for t, p in pairs
    ]


def gripper_mm_to_deg(w_mm: float) -> float:
    w = min(90.0, max(5.0, w_mm))
    return 90.0 + GRIP_DIRECTION * (w - W_CENTER) / MM_PER_DEG


def grip_gesture(lm: np.ndarray):
    n = sum(fingers_up(lm))
    if n == 4:
        return "open"
    if n == 0:
        return "close"
    return None


class GripperCmd:
    def __init__(self, hold: int = 5):
        self.hold = hold
        self.cand = None
        self.n = 0
        self.state = "open"

    def update(self, g):
        if g == self.cand:
            self.n += 1
        else:
            self.cand, self.n = g, 1
        if g and self.n >= self.hold:
            self.state = g
        target_mm = 90.0 if self.state == "open" else 5.0
        return round(gripper_mm_to_deg(target_mm)), target_mm


def map_hand_to_angles(lm: np.ndarray, gripper: GripperCmd):
    # Etap 1: bezpośrednie mapowanie 6 kanałów (0..5)
    # 0: podstawa (x dłoni: 0.15..0.85 -> 180..0° przy lustrze)
    a0 = lerp_clamped(lm[0, 0], (0.15, 0.85), (180.0, 0.0))
    # 1: bark (y dłoni: wyżej na ekranie = mniejsze y -> większy kąt)
    a1 = lerp_clamped(lm[0, 1], (0.20, 0.85), (130.0, 25.0))
    # 2: łokieć (skala dłoni: większa skala = bliżej kamery -> wysunięcie)
    scale = hand_scale(lm)
    a2 = lerp_clamped(scale, (0.08, 0.25), (30.0, 120.0))
    # 3: nadgarstek pochylenie
    a3 = lerp_clamped(wrist_pitch_deg(lm), (-45.0, 45.0), (45.0, 135.0))
    # 4: nadgarstek obrót
    a4 = lerp_clamped(wrist_roll_deg(lm), (-60.0, 60.0), (30.0, 150.0))
    # 5: chwytak
    a5, grip_mm = gripper.update(grip_gesture(lm))

    return [a0, a1, a2, a3, a4, a5], grip_mm, scale
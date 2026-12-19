import numpy as np
import pytest

from host.config import GripperConfig, load_config
from host.motion.mapping import (
    GripperCmd,
    RollTracker,
    fingers_up,
    grip_gesture,
    gripper_mm_to_deg,
    hand_scale,
    lerp_clamped,
    map_hand_to_angles,
    wrist_pitch_deg,
    wrist_roll_deg,
)


def _make_hand(
    x_wrist: float = 0.5,
    y_wrist: float = 0.7,
    scale_len: float = 0.15,
    fingers_open: bool = True,
) -> np.ndarray:
    """Tworzy syntetyczną tablicę 21x3 punktów dłoni w układzie [0..1]."""
    lm = np.zeros((21, 3), dtype=np.float32)
    lm[0] = [x_wrist, y_wrist, 0.0]  # nadgarstek
    lm[9] = [x_wrist, y_wrist - scale_len, 0.0]  # nasada środkowego palca
    lm[5] = [x_wrist - scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]
    lm[17] = [x_wrist + scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]

    # (MCP/PIP, TIP) dla palców: wskazujący, środkowy, serdeczny, mały
    finger_pairs = ((6, 8), (10, 12), (14, 16), (18, 20))
    for pip_idx, tip_idx in finger_pairs:
        lm[pip_idx] = [x_wrist, y_wrist - scale_len * 1.1, 0.0]
        if fingers_open:
            # Czubek daleko od nadgarstka (palec wyprostowany)
            lm[tip_idx] = [x_wrist, y_wrist - scale_len * 2.0, 0.0]
        else:
            # Czubek bliżej nadgarstka niż staw PIP (pięść / palec zgięty)
            lm[tip_idx] = [x_wrist, y_wrist - scale_len * 0.9, 0.0]
    return lm


def test_lerp_clamped_boundaries_and_zero_span():
    assert lerp_clamped(0.5, (0.0, 1.0), (0.0, 180.0)) == pytest.approx(90.0)
    assert lerp_clamped(-0.5, (0.0, 1.0), (0.0, 180.0)) == pytest.approx(0.0)
    assert lerp_clamped(1.5, (0.0, 1.0), (0.0, 180.0)) == pytest.approx(180.0)
    assert lerp_clamped(0.5, (0.5, 0.5), (20.0, 120.0)) == pytest.approx(20.0)


def test_hand_scale_and_fingers_up():
    hand_open = _make_hand(scale_len=0.20, fingers_open=True)
    hand_fist = _make_hand(scale_len=0.20, fingers_open=False)

    assert hand_scale(hand_open) == pytest.approx(0.20)
    assert fingers_up(hand_open) == [True, True, True, True]
    assert fingers_up(hand_fist) == [False, False, False, False]


def test_grip_gesture_open_close_and_neutral():
    assert grip_gesture(_make_hand(fingers_open=True)) == "open"
    assert grip_gesture(_make_hand(fingers_open=False)) == "close"

    partial = _make_hand(fingers_open=True)
    # Zegnij dwa czubki palców -> pozycja pośrednia (2 wyprostowane palce -> None)
    partial[8, 1] = partial[0, 1] - 0.10
    partial[12, 1] = partial[0, 1] - 0.10
    assert grip_gesture(partial) is None


def test_gripper_hysteresis_and_intermediate_poses():
    cmd = GripperCmd(hold=5)
    # Start: otwarty (90 mm)
    for _ in range(4):
        deg, mm = cmd.update("close")
        assert mm == 90.0
        assert deg == round(gripper_mm_to_deg(90.0))

    # 5. klatka z rzędu z "close" przełącza stan na zamknięcie (5 mm)
    deg, mm = cmd.update("close")
    assert mm == 5.0
    assert deg == round(gripper_mm_to_deg(5.0))

    # Pozycje pośrednie (None) nie zmieniają stanu ani nie kasują ciągłości w prosty sposób
    for _ in range(10):
        deg, mm = cmd.update(None)
        assert mm == 5.0
        assert deg == round(gripper_mm_to_deg(5.0))

    # Powrót do "open" wymaga 5 kolejnych klatek
    for _ in range(4):
        _, mm = cmd.update("open")
        assert mm == 5.0
    _, mm = cmd.update("open")
    assert mm == 90.0


def test_map_hand_to_angles_motion_directions():
    gripper = GripperCmd(hold=5)

    left_hand = _make_hand(x_wrist=0.15, y_wrist=0.70, scale_len=0.10, fingers_open=True)
    right_hand = _make_hand(x_wrist=0.85, y_wrist=0.30, scale_len=0.25, fingers_open=True)

    angles_left, _, _ = map_hand_to_angles(left_hand, gripper)
    angles_right, _, _ = map_hand_to_angles(right_hand, gripper)

    assert len(angles_left) == 6
    assert len(angles_right) == 6

    # Lewa strona kadru daje większy kąt podstawy niż prawa (przy lustrze 180 -> 0)
    assert angles_left[0] > angles_right[0]
    # Wyżej na ekranie (mniejsze y) daje większy kąt barku
    assert angles_right[1] > angles_left[1]
    # Bliżej kamery (większa skala) = wysunięcie = mniejsze zgięcie łokcia (konwencja jak w IK)
    assert angles_right[2] < angles_left[2]

    for a in angles_left + angles_right:
        assert 0.0 <= a <= 180.0



def test_wrist_pitch_deg_orientations():
    upright = _make_hand()
    assert wrist_pitch_deg(upright) == pytest.approx(0.0, abs=1e-4)

    tilted_right = _make_hand()
    tilted_right[9] = [tilted_right[0, 0] + 0.1, tilted_right[0, 1] - 0.1, 0.0]
    assert wrist_pitch_deg(tilted_right) == pytest.approx(45.0, abs=1e-3)

    tilted_left = _make_hand()
    tilted_left[9] = [tilted_left[0, 0] - 0.1, tilted_left[0, 1] - 0.1, 0.0]
    assert wrist_pitch_deg(tilted_left) == pytest.approx(-45.0, abs=1e-3)


def test_wrist_roll_deg_continuous_for_both_hands():
    # Prawa dłoń (5 po lewej, 17 po prawej), poziomo -> 0°
    right_flat = _make_hand()
    assert wrist_roll_deg(right_flat) == pytest.approx(0.0, abs=1e-4)

    # Lewa dłoń / odbita (5 po prawej, 17 po lewej), poziomo -> również 0°, bez skoku ±180°
    left_flat = _make_hand()
    left_flat[5], left_flat[17] = left_flat[17].copy(), left_flat[5].copy()
    assert wrist_roll_deg(left_flat) == pytest.approx(0.0, abs=1e-4)

    # Lekki przechył w prawo (prawa strona niżej = większe y) daje taki sam znak dla obu dłoni
    right_tilt = right_flat.copy()
    right_tilt[17, 1] += 0.05
    left_tilt = left_flat.copy()
    left_tilt[5, 1] += 0.05
    assert wrist_roll_deg(right_tilt) < 0.0
    assert wrist_roll_deg(left_tilt) == pytest.approx(wrist_roll_deg(right_tilt), abs=1e-3)


def test_gripper_mm_to_deg_and_direction():
    assert gripper_mm_to_deg(47.5) == pytest.approx(90.0)
    assert gripper_mm_to_deg(5.0) == pytest.approx(8.83, abs=0.1)
    assert gripper_mm_to_deg(90.0) == pytest.approx(171.17, abs=0.1)
    # Clamping poza [5, 90]
    assert gripper_mm_to_deg(-10.0) == pytest.approx(gripper_mm_to_deg(5.0))
    assert gripper_mm_to_deg(200.0) == pytest.approx(gripper_mm_to_deg(90.0))
    # Odwrócony kierunek
    rev_cfg = GripperConfig(direction=-1)
    assert gripper_mm_to_deg(90.0, gripper_cfg=rev_cfg) == pytest.approx(8.83, abs=0.1)
    assert gripper_mm_to_deg(5.0, gripper_cfg=rev_cfg) == pytest.approx(171.17, abs=0.1)


def test_map_hand_to_angles_respects_config_limits():
    cfg = load_config()
    gripper = GripperCmd.from_config(cfg.gripper)
    hand = _make_hand(x_wrist=0.0, y_wrist=0.0, scale_len=0.9, fingers_open=True)
    angles, grip_mm, _ = map_hand_to_angles(hand, gripper, config=cfg)

    assert grip_mm == 90.0
    for angle, joint in zip(angles, cfg.joints):
        assert joint.min_deg <= angle <= joint.max_deg


def test_roll_tracker_removes_jump_at_vertical_knuckle_line():
    tracker = RollTracker()
    # Dłoń obraca się płynnie od 80° do 100°; wrist_roll_deg zwraca wartości modulo 180
    raw_seq = [80.0, 85.0, 89.0, -89.0, -85.0, -80.0]
    out = [tracker.update(v) for v in raw_seq]
    assert out == pytest.approx([80.0, 85.0, 89.0, 91.0, 95.0, 100.0])
    # Brak skoku większego niż kilka stopni między klatkami
    assert max(abs(b - a) for a, b in zip(out, out[1:])) < 10.0

    tracker.reset()
    assert tracker.update(-89.0) == pytest.approx(-89.0)


def test_map_hand_to_angles_roll_continuous_with_tracker():
    cfg = load_config()
    gripper = GripperCmd.from_config(cfg.gripper)
    tracker = RollTracker()
    servo_roll = []
    for ang in range(60, 121, 5):
        hand = _make_hand()
        rad = np.radians(ang)
        center = hand[0, :2] + np.array([0.0, -0.13], dtype=np.float32)
        half = 0.05
        # Linia knykci 5 -> 17 obrócona o `ang` stopni (oś y obrazu w dół)
        hand[5, :2] = center - half * np.array([np.cos(rad), -np.sin(rad)], dtype=np.float32)
        hand[17, :2] = center + half * np.array([np.cos(rad), -np.sin(rad)], dtype=np.float32)
        angles, _, _ = map_hand_to_angles(hand, gripper, config=cfg, roll_tracker=tracker)
        servo_roll.append(angles[4])
    # Bez trackera serwo przeskoczyłoby z 150° na 30° przy 90°; z trackerem zostaje na krańcu
    assert max(abs(b - a) for a, b in zip(servo_roll, servo_roll[1:])) < 20.0

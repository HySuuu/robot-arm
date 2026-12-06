import numpy as np
import pytest

from host.mapping import (
    GripperCmd,
    fingers_up,
    grip_gesture,
    gripper_mm_to_deg,
    hand_scale,
    lerp_clamped,
    map_hand_to_angles,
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
    # Bliżej kamery (większa skala) daje większy kąt łokcia
    assert angles_right[2] > angles_left[2]

    for a in angles_left + angles_right:
        assert 0.0 <= a <= 180.0
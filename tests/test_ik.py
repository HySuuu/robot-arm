from dataclasses import replace
import math
from pathlib import Path

import numpy as np
import pytest

from host.config import KinematicsConfig, load_config
from host.ik import (
    forward_kinematics_2d,
    forward_kinematics_from_servos,
    geom_to_servo,
    map_hand_to_angles_ik,
    servo_to_geom,
    solve_ik_2d,
)
from host.main import main, run_replay, save_recorded_landmarks
from host.motion.mapping import GripperCmd


def _make_hand(
    x_wrist: float = 0.5,
    y_wrist: float = 0.5,
    scale_len: float = 0.16,
    pitch_dx: float = 0.0,
    fingers_open: bool = True,
) -> np.ndarray:
    lm = np.zeros((21, 3), dtype=np.float32)
    lm[0] = [x_wrist, y_wrist, 0.0]
    lm[9] = [x_wrist + pitch_dx, y_wrist - scale_len, 0.0]
    lm[5] = [x_wrist - scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]
    lm[17] = [x_wrist + scale_len * 0.35, y_wrist - scale_len * 0.85, 0.0]
    for pip_idx, tip_idx in ((6, 8), (10, 12), (14, 16), (18, 20)):
        lm[pip_idx] = [x_wrist, y_wrist - scale_len * 1.1, 0.0]
        tip_mult = 2.0 if fingers_open else 0.9
        lm[tip_idx] = [x_wrist, y_wrist - scale_len * tip_mult, 0.0]
    return lm


def test_forward_kinematics_matches_cad_pose():
    kin = KinematicsConfig(l1_mm=140.0, l2_mm=120.0, z_base_mm=109.0, l_tool_mm=95.0)
    pose = forward_kinematics_2d(40.0, -55.0, 15.0, kin)

    expected_r = 140.0 * math.cos(math.radians(40.0)) + 120.0 * math.cos(math.radians(-15.0))
    expected_z = 109.0 + 140.0 * math.sin(math.radians(40.0)) + 120.0 * math.sin(math.radians(-15.0))

    assert pose.wrist[0] == pytest.approx(expected_r, abs=1e-4)
    assert pose.wrist[1] == pytest.approx(expected_z, abs=1e-4)
    assert pose.gripper_pitch_deg == pytest.approx(0.0, abs=1e-6)
    # Chwytak poziomy -> końcówka ma to samo z co nadgarstek i r większe o l_tool_mm
    assert pose.tip[0] == pytest.approx(expected_r + 95.0, abs=1e-4)
    assert pose.tip[1] == pytest.approx(expected_z, abs=1e-4)


def test_servo_geom_roundtrip_and_rest_pose():
    cfg = load_config()
    t1, t2, t3 = servo_to_geom(
        cfg.rest_angles[1], cfg.rest_angles[2], cfg.rest_angles[3], cfg.kinematics
    )
    assert (t1, t2, t3) == pytest.approx((75.0, -110.0, 0.0))
    assert geom_to_servo(t1, t2, t3, cfg.kinematics) == pytest.approx((75.0, 110.0, 90.0))

    pose = forward_kinematics_from_servos(cfg.rest_angles, cfg.kinematics)
    assert pose.wrist[0] > 0.0


def test_ik_fk_roundtrip_grid_and_level_gripper():
    cfg = load_config()
    checked = 0
    for r in (120.0, 150.0, 180.0, 210.0, 235.0):
        for z in (60.0, 110.0, 160.0, 210.0):
            res = solve_ik_2d(r, z, desired_pitch_deg=0.0, cfg=cfg)
            assert math.isfinite(res.servo_shoulder_deg)
            assert math.isfinite(res.servo_elbow_deg)
            assert math.isfinite(res.servo_wrist_deg)
            # Zawsze w limitach serw
            assert cfg.joints[1].min_deg <= res.servo_shoulder_deg <= cfg.joints[1].max_deg
            assert cfg.joints[2].min_deg <= res.servo_elbow_deg <= cfg.joints[2].max_deg
            assert cfg.joints[3].min_deg <= res.servo_wrist_deg <= cfg.joints[3].max_deg
            if res.reachable and res.within_limits:
                assert res.pose.wrist[0] == pytest.approx(r, abs=1e-3)
                assert res.pose.wrist[1] == pytest.approx(z, abs=1e-3)
                assert res.pose.gripper_pitch_deg == pytest.approx(0.0, abs=1e-3)
                checked += 1
    assert checked >= 15


def test_ik_out_of_reach_clamps_safely_without_nan():
    cfg = load_config()
    for r, z in ((500.0, 500.0), (0.0, 109.0), (-50.0, 100.0), (10.0, 109.0)):
        res = solve_ik_2d(r, z, cfg=cfg)
        assert res.reachable is False
        for val in (res.servo_shoulder_deg, res.servo_elbow_deg, res.servo_wrist_deg):
            assert math.isfinite(val)
        assert cfg.joints[1].min_deg <= res.servo_shoulder_deg <= cfg.joints[1].max_deg
        assert cfg.joints[2].min_deg <= res.servo_elbow_deg <= cfg.joints[2].max_deg
        assert cfg.joints[3].min_deg <= res.servo_wrist_deg <= cfg.joints[3].max_deg


def test_ik_elbow_up_is_higher_than_elbow_down():
    base = load_config()
    # Konfiguracja z łokciem zginającym się w obie strony (zero serwa w 90°), aby obie
    # gałęzie rozwiązania mieściły się w limitach serw
    joints = list(base.joints)
    joints[1] = replace(joints[1], min_deg=0.0)
    joints[2] = replace(joints[2], min_deg=0.0, max_deg=180.0, rest_deg=90.0)
    cfg = replace(
        base,
        joints=tuple(joints),
        kinematics=replace(base.kinematics, elbow_zero_deg=90.0),
    )
    up = solve_ik_2d(265.0, 315.0, cfg=cfg, elbow_up=True)
    down = solve_ik_2d(265.0, 315.0, cfg=cfg, elbow_up=False)
    assert up.reachable and down.reachable
    assert up.pose.elbow[1] > down.pose.elbow[1]


def test_map_hand_to_angles_ik_decouples_height_and_reach():
    cfg = load_config()
    gripper = GripperCmd.from_config(cfg.gripper)

    low = _make_hand(y_wrist=0.75, scale_len=0.16)
    high = _make_hand(y_wrist=0.30, scale_len=0.16)
    far = _make_hand(y_wrist=0.50, scale_len=0.22)
    near = _make_hand(y_wrist=0.50, scale_len=0.10)

    a_low, _, _, ik_low = map_hand_to_angles_ik(low, gripper, config=cfg, keep_level=True)
    a_high, _, _, ik_high = map_hand_to_angles_ik(high, gripper, config=cfg, keep_level=True)
    a_far, _, _, ik_far = map_hand_to_angles_ik(far, gripper, config=cfg, keep_level=True)
    a_near, _, _, ik_near = map_hand_to_angles_ik(near, gripper, config=cfg, keep_level=True)

    # Podniesienie dłoni podnosi z nadgarstka przy stałym r
    assert ik_high.pose.wrist[1] > ik_low.pose.wrist[1] + 50.0
    assert ik_high.pose.wrist[0] == pytest.approx(ik_low.pose.wrist[0], abs=1.0)
    # Zbliżenie dłoni wysuwa r nadgarstka przy stałym z
    assert ik_far.pose.wrist[0] > ik_near.pose.wrist[0] + 50.0
    assert ik_far.pose.wrist[1] == pytest.approx(ik_near.pose.wrist[1], abs=1.0)
    # Chwytak pozostaje poziomy
    assert ik_low.pose.gripper_pitch_deg == pytest.approx(0.0, abs=1e-2)
    assert ik_high.pose.gripper_pitch_deg == pytest.approx(0.0, abs=1e-2)

    # Wyłączenie poziomowania pozwala pochylać chwytak dłonią
    tilted = _make_hand(y_wrist=0.50, scale_len=0.16, pitch_dx=0.10)
    _, _, _, ik_tilted = map_hand_to_angles_ik(tilted, gripper, config=cfg, keep_level=False)
    assert abs(ik_tilted.pose.gripper_pitch_deg) > 10.0

    for ang_list in (a_low, a_high, a_far, a_near):
        for a, j in zip(ang_list, cfg.joints):
            assert j.min_deg <= a <= j.max_deg


def test_replay_and_cli_work_in_ik_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    cfg = load_config()
    frames = [_make_hand(x_wrist=0.4 + i * 0.05, y_wrist=0.6 - i * 0.05) for i in range(4)]
    rec_path = tmp_path / "ik_rec.npy"
    save_recorded_landmarks(frames, rec_path)
    capsys.readouterr()

    results = run_replay(rec_path, cfg, dry_run=False, use_ik=True, no_gui=True)
    assert len(results) == 4
    assert all(r.ik is not None for r in results)

    main(["--replay", str(rec_path), "--ik", "--no-gui", "--dry-run"])
    lines = [line.strip() for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 4


def test_ik_out_of_limits_keeps_wrist_close_to_target():
    cfg = load_config()
    # Punkt w strefie roboczej, ale wymagający barku poniżej limitu 15°
    res = solve_ik_2d(340.0, 40.0, cfg=cfg)
    assert res.within_limits is False
    err = math.hypot(res.pose.wrist[0] - res.clamped_r_mm, res.pose.wrist[1] - res.clamped_z_mm)
    # Wcześniej (niezależne przycinanie serw) błąd wynosił ok. 87 mm
    assert err < 35.0
    assert cfg.joints[1].min_deg <= res.servo_shoulder_deg <= cfg.joints[1].max_deg
    assert cfg.joints[2].min_deg <= res.servo_elbow_deg <= cfg.joints[2].max_deg

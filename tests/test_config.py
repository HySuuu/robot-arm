from pathlib import Path

import pytest

from host.config import load_config


def test_default_config_matches_spec():
    cfg = load_config()
    assert len(cfg.joints) == 6
    assert cfg.joint_limits == [
        (0.0, 180.0),
        (15.0, 150.0),
        (0.0, 135.0),
        (0.0, 180.0),
        (0.0, 180.0),
        (9.0, 171.0),
    ]
    assert cfg.rest_angles == [90.0, 75.0, 110.0, 90.0, 90.0, 90.0]
    assert cfg.gripper.direction in (-1, 1)
    assert cfg.kinematics.l1_mm == pytest.approx(200.0)
    assert cfg.kinematics.l2_mm == pytest.approx(180.0)


def test_partial_custom_yaml_preserves_defaults(tmp_path: Path):
    cfg_file = tmp_path / "custom.yaml"
    cfg_file.write_text(
        "filter:\n  ema_alpha: 0.5\n  deadband_deg: 2.5\ngripper:\n  direction: -1\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_file)
    assert cfg.filter.ema_alpha == pytest.approx(0.5)
    assert cfg.filter.deadband_deg == pytest.approx(2.5)
    assert cfg.gripper.direction == -1
    # Nienadpisane sekcje zachowują wartości domyślne
    assert cfg.serial.baudrate == 115200
    assert len(cfg.joints) == 6


@pytest.mark.parametrize(
    "yaml_content",
    [
        "filter:\n  ema_alpha: 0.0\n",
        "filter:\n  ema_alpha: 1.5\n",
        "filter:\n  deadband_deg: -0.5\n",
        "gripper:\n  direction: 2\n",
        "gripper:\n  hold_frames: 0\n",
        "gripper:\n  direction: 1.5\n",
        "gripper:\n  w_center: 120.0\n",
        "filter:\n  filter_gripper: maybe\n",
        "camera:\n  width: 0\n",
        "mediapipe:\n  min_detection_confidence: 1.5\n",
        "joints:\n  - {channel: 0, name: a, min: 0, max: 180}\n",
        "joints:\n  - 5\n",
        "firmware:\n  fsr_threshold: 200\n  fsr_release: 250\n",
        "firmware:\n  max_speed_deg_s: [100, 100]\n",
        "firmware:\n  pulse_min_us: [2500, 500, 500, 500, 500, 500]\n",
        "joints:\n  - {channel: 0, name: base, min: 0, max: 180, rest: 90}\n",
        (
            "joints:\n"
            "  - {channel: 0, name: a, min: 100, max: 50, rest: 75}\n"
            "  - {channel: 1, name: b, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 2, name: c, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 3, name: d, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 4, name: e, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 5, name: f, min: 0, max: 180, rest: 90}\n"
        ),
        (
            "joints:\n"
            "  - {channel: 0, name: a, min: 20, max: 100, rest: 10}\n"
            "  - {channel: 1, name: b, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 2, name: c, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 3, name: d, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 4, name: e, min: 0, max: 180, rest: 90}\n"
            "  - {channel: 5, name: f, min: 0, max: 180, rest: 90}\n"
        ),
    ],
)
def test_invalid_config_rejected(tmp_path: Path, yaml_content: str):
    cfg_file = tmp_path / "bad.yaml"
    cfg_file.write_text(yaml_content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(cfg_file)


def test_quoted_booleans_are_parsed_strictly(tmp_path: Path):
    cfg_file = tmp_path / "bools.yaml"
    cfg_file.write_text(
        'filter:\n  filter_gripper: "false"\ncamera:\n  flip_horizontal: "no"\n',
        encoding="utf-8",
    )
    cfg = load_config(cfg_file)
    # Wcześniej bool("false") dawało True
    assert cfg.filter.filter_gripper is False
    assert cfg.camera.flip_horizontal is False

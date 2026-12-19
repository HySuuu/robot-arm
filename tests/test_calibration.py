from pathlib import Path

import pytest

from host.config import DEFAULT_CONFIG_PATH, load_config
from tools.calibration import export
from tools.sync_config import sync_config


def test_calibration_copy(tmp_path: Path):
    original = DEFAULT_CONFIG_PATH.read_bytes()
    target = tmp_path / "proba"
    export(DEFAULT_CONFIG_PATH, target, 3, 92, (600, 2400), -1, (300, 180))
    cfg = load_config(target / "config.yaml")
    assert cfg.joints[3].rest_deg == 92
    assert cfg.firmware.pulse_min_us[3] == 600
    assert cfg.firmware.pulse_min_us[0] == 500
    assert cfg.gripper.direction == -1
    assert cfg.firmware.fsr_threshold == 300
    assert sync_config(target / "config.yaml", target / "config.h", check_only=True)
    assert DEFAULT_CONFIG_PATH.read_bytes() == original
    with pytest.raises(FileExistsError):
        export(DEFAULT_CONFIG_PATH, target, 0)


def test_calibration_rejects_bad_range(tmp_path):
    target = tmp_path / "proba"
    with pytest.raises(ValueError):
        export(DEFAULT_CONFIG_PATH, target, 1, pulses=(2000, 1000))
    assert not target.exists()

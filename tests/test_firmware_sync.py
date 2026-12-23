from pathlib import Path
import shutil
import subprocess

import pytest

from host.config import load_config
from tools.sync_config import DEFAULT_HEADER_PATH, render_config_header, sync_config

REPO_ROOT = Path(__file__).resolve().parent.parent
FIRMWARE_DIR = REPO_ROOT / "firmware" / "arm_controller"
CPP_TEST_SRC = REPO_ROOT / "tests" / "test_firmware_logic.cpp"


def test_firmware_config_header_is_in_sync_with_yaml():
    assert DEFAULT_HEADER_PATH.exists(), "Brak firmware/arm_controller/config.h"
    assert sync_config(check_only=True), (
        "firmware/arm_controller/config.h nie jest zgodny z host/config.yaml — "
        "uruchom: python tools/sync_config.py"
    )


def test_sync_config_roundtrip_and_drift_detection(tmp_path: Path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "gripper:\n  direction: -1\nfirmware:\n  fsr_threshold: 310\n  fsr_release: 200\n",
        encoding="utf-8",
    )
    out_header = tmp_path / "config.h"

    assert sync_config(cfg_file, out_header, check_only=True) is False
    assert sync_config(cfg_file, out_header, check_only=False) is True
    assert sync_config(cfg_file, out_header, check_only=True) is True

    text = out_header.read_text(encoding="utf-8")
    assert "GRIP_DIRECTION = -1;" in text
    assert "FSR_THRESHOLD = 310;" in text
    assert "FSR_RELEASE = 200;" in text

    # Modyfikacja nagłówka jest wykrywana przez --check
    out_header.write_text(text.replace("310", "999"), encoding="utf-8")
    assert sync_config(cfg_file, out_header, check_only=True) is False


def test_render_config_header_contains_all_joint_arrays():
    cfg = load_config()
    rendered = render_config_header(cfg)
    assert "MIN_DEG[NUM_SERVOS] = {0.0f, 15.0f, 0.0f, 0.0f, 0.0f, 9.0f};" in rendered
    assert "MAX_DEG[NUM_SERVOS] = {180.0f, 150.0f, 135.0f, 180.0f, 180.0f, 171.0f};" in rendered
    assert "REST_DEG[NUM_SERVOS] = {90.0f, 75.0f, 110.0f, 90.0f, 90.0f, 90.0f};" in rendered


def test_firmware_cpp_logic_unit_tests(tmp_path: Path):
    gpp = shutil.which("g++")
    if gpp is None:
        pytest.skip("Brak kompilatora g++ w PATH")

    exe_path = tmp_path / "test_firmware_logic.exe"
    compile_res = subprocess.run(
        [
            gpp,
            "-std=c++11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{FIRMWARE_DIR}",
            str(CPP_TEST_SRC),
            "-o",
            str(exe_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compile_res.returncode == 0, (
        f"Błąd kompilacji testów C++:\nSTDOUT:\n{compile_res.stdout}\nSTDERR:\n{compile_res.stderr}"
    )

    run_res = subprocess.run(
        [str(exe_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run_res.returncode == 0, f"Błąd testów C++:\nSTDOUT:\n{run_res.stdout}\nSTDERR:\n{run_res.stderr}"
    assert "ALL FIRMWARE C++ TESTS PASSED" in run_res.stdout


def test_service_commands(tmp_path):
    service = REPO_ROOT / "tools" / "servo_setup"
    assert sync_config(header_path=service / "config.h", check_only=True)
    compiler = shutil.which("g++")
    if not compiler:
        pytest.skip("Brak kompilatora g++")
    source = tmp_path / "service.cpp"
    source.write_text(
        r"""
#include "commands.h"
#include <cassert>
int main() {
    Command c;
    const char* invalid[] = {"", "x1", "m!", "t", "t ", "t 6", "t 2a", "1 abc", "1 0",
                             "1 151", "2 136", "0 99999", "5 8", "5 172", "0 12x", "o!"};
    for (auto s: invalid) assert(!parseCommand(s, c));
    const char* valid[] = {"m", "x", "o", "t 0", "t 5", "1 15", "1 150", "5 9", "2 135", "5 171"};
    for (auto s: valid) assert(parseCommand(s, c));
}
""",
        encoding="utf-8",
    )
    exe = tmp_path / "service.exe"
    subprocess.run([compiler, "-std=c++11", f"-I{service}", str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)


def test_pwm_fault(tmp_path):
    compiler = shutil.which("g++")
    if not compiler:
        pytest.skip("Brak kompilatora g++")
    exe = tmp_path / "pwm.exe"
    tests = REPO_ROOT / "tests"
    subprocess.run(
        [
            compiler,
            "-std=c++11",
            f"-I{FIRMWARE_DIR}",
            f"-I{tests / 'arduino_mock'}",
            str(tests / "test_pwm.cpp"),
            "-o",
            str(exe),
        ],
        check=True,
    )
    subprocess.run([str(exe)], check=True, timeout=5)

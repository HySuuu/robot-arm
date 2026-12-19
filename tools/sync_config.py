"""Generator firmware/arm_controller/config.h na podstawie host/config.yaml.

Zapewnia pełną zgodność limitów kątów, pozycji spoczynkowej, watchdoga, kierunku chwytaka
oraz kalibracji impulsów PWM między programem na laptopie a firmware Arduino.

Użycie:
    python tools/sync_config.py           # generuje firmware/arm_controller/config.h
    python tools/sync_config.py --check   # sprawdza, czy plik jest aktualny (kod wyjścia 0/1)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from host.config import DEFAULT_CONFIG_PATH, AppConfig, load_config  # noqa: E402

DEFAULT_HEADER_PATH = REPO_ROOT / "firmware" / "arm_controller" / "config.h"


def _fmt_floats(values: list[float] | tuple[float, ...]) -> str:
    return ", ".join(f"{float(v)!r}f" for v in values)


def _fmt_ints(values: list[int] | tuple[int, ...]) -> str:
    return ", ".join(str(int(v)) for v in values)


def render_config_header(cfg: AppConfig) -> str:
    fw = cfg.firmware
    min_deg = [j.min_deg for j in cfg.joints]
    max_deg = [j.max_deg for j in cfg.joints]
    rest_deg = [j.rest_deg for j in cfg.joints]
    joint_names = ", ".join(f"{j.channel}:{j.name}" for j in cfg.joints)

    return (
        "// ============================================================================\n"
        "// PLIK GENEROWANY AUTOMATYCZNIE z host/config.yaml — nie edytuj ręcznie.\n"
        "// Aby zaktualizować po zmianie host/config.yaml, uruchom:\n"
        "//   python tools/sync_config.py\n"
        "// ============================================================================\n"
        "#ifndef ARM_CONTROLLER_CONFIG_H\n"
        "#define ARM_CONTROLLER_CONFIG_H\n"
        "\n"
        "#include <stdint.h>\n"
        "\n"
        "namespace arm_cfg {\n"
        "\n"
        "static constexpr uint8_t NUM_SERVOS = 6;\n"
        "static constexpr uint8_t GRIP_CHANNEL = 5;\n"
        "\n"
        f"static constexpr uint32_t SERIAL_BAUDRATE = {cfg.serial.baudrate}UL;\n"
        f"static constexpr uint32_t WATCHDOG_MS = {cfg.serial.watchdog_ms}UL;\n"
        "\n"
        f"static constexpr uint8_t MOTORINO_OE_PIN = {fw.motorino_oe_pin};\n"
        f"static constexpr uint8_t PCA9685_ADDR = 0x{fw.pca9685_addr:02X};\n"
        f"static constexpr uint8_t FSR_ANALOG_CH = {fw.fsr_pin};\n"
        "\n"
        f"static constexpr uint16_t STARTUP_DELAY_MS = {fw.startup_delay_ms};\n"
        f"static constexpr uint16_t LOOP_DT_MS = {fw.loop_dt_ms};\n"
        "\n"
        f"static constexpr int8_t GRIP_DIRECTION = {cfg.gripper.direction};\n"
        f"static constexpr uint16_t FSR_THRESHOLD = {fw.fsr_threshold};\n"
        f"static constexpr uint16_t FSR_RELEASE = {fw.fsr_release};\n"
        f"static constexpr float FSR_OPEN_MARGIN_DEG = {float(fw.fsr_open_margin_deg)!r}f;\n"
        "\n"
        f"// Kanały: {joint_names}\n"
        f"static constexpr float MIN_DEG[NUM_SERVOS] = {{{_fmt_floats(min_deg)}}};\n"
        f"static constexpr float MAX_DEG[NUM_SERVOS] = {{{_fmt_floats(max_deg)}}};\n"
        f"static constexpr float REST_DEG[NUM_SERVOS] = {{{_fmt_floats(rest_deg)}}};\n"
        f"static constexpr float MAX_SPEED_DEG_S[NUM_SERVOS] = {{{_fmt_floats(fw.max_speed_deg_s)}}};\n"
        f"static constexpr uint16_t PULSE_MIN_US[NUM_SERVOS] = {{{_fmt_ints(fw.pulse_min_us)}}};\n"
        f"static constexpr uint16_t PULSE_MAX_US[NUM_SERVOS] = {{{_fmt_ints(fw.pulse_max_us)}}};\n"
        "\n"
        "}  // namespace arm_cfg\n"
        "\n"
        "#endif  // ARM_CONTROLLER_CONFIG_H\n"
    )


def sync_config(
    config_path: Path = DEFAULT_CONFIG_PATH,
    header_path: Path = DEFAULT_HEADER_PATH,
    *,
    check_only: bool = False,
) -> bool:
    """Generuje lub sprawdza plik config.h. Zwraca True, jeśli plik jest aktualny."""
    cfg = load_config(config_path)
    expected = render_config_header(cfg)

    if check_only:
        if not header_path.exists():
            return False
        return header_path.read_text(encoding="utf-8") == expected

    header_path.parent.mkdir(parents=True, exist_ok=True)
    header_path.write_text(expected, encoding="utf-8", newline="\n")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Synchronizuje firmware/arm_controller/config.h z host/config.yaml."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_HEADER_PATH)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Tylko sprawdź, czy config.h jest aktualny (nie zapisuj)",
    )
    args = parser.parse_args(argv)

    ok = sync_config(args.config, args.out, check_only=args.check)
    if args.out == DEFAULT_HEADER_PATH:
        service = REPO_ROOT / "tools" / "servo_setup" / "config.h"
        ok = sync_config(args.config, service, check_only=args.check) and ok
    if args.check:
        if ok:
            print(f"[OK] {args.out} jest zgodny z {args.config}.")
            return 0
        print(
            f"[BŁĄD] Nagłówek sterownika lub serwisu nie jest zsynchronizowany z {args.config}. "
            "Uruchom: python tools/sync_config.py",
            file=sys.stderr,
        )
        return 1

    print(f"[OK] Wygenerowano {args.out} z {args.config}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

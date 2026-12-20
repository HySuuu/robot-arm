"""Generowanie konfiguracji kontrolera i programu serwisowego."""
from pathlib import Path

from host.config import DEFAULT_CONFIG_PATH, AppConfig, load_config

DEFAULT_HEADER_PATH = Path(__file__).resolve().parents[2] / "firmware/arm_controller/config.h"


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

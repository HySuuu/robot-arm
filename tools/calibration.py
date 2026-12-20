"""Podgląd i zapis propozycji kalibracji. Bez połączenia z ramieniem."""

import argparse
from pathlib import Path

from host.config import DEFAULT_CONFIG_PATH, load_config
from host.config.calibration import export


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", type=int, choices=range(6), required=True)
    parser.add_argument("--rest", type=int)
    parser.add_argument("--pulses", nargs=2, type=int, metavar=("MIN", "MAX"))
    parser.add_argument("--direction", type=int, choices=(-1, 1))
    parser.add_argument("--fsr", type=int, nargs=2, metavar=("PROG", "ZWOLNIENIE"))
    parser.add_argument("--out", type=Path, help="Nowy katalog na config.yaml i config.h")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    args = parser.parse_args()
    cfg = load_config(args.config)
    ch = args.channel
    fw = cfg.firmware
    print(cfg.joints[ch], "PWM [µs]", fw.pulse_min_us[ch], fw.pulse_max_us[ch])
    print("FSR", fw.fsr_threshold, fw.fsr_release, "Kierunek chwytaka", cfg.gripper.direction)
    if args.out:
        export(args.config, args.out, ch, args.rest, args.pulses, args.direction, args.fsr)
        print("Sprawdź różnice w", args.out, "przed przeniesieniem ustawień.")
    elif any(x is not None for x in (args.rest, args.pulses, args.direction, args.fsr)):
        parser.error("Podaj --out, aby wyeksportować ustawienia.")


if __name__ == "__main__":
    main()

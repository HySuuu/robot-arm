"""Podgląd i zapis propozycji kalibracji. Bez połączenia z ramieniem."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from ruamel.yaml import YAML

from host.config import DEFAULT_CONFIG_PATH, load_config
from tools.sync_config import sync_config


def export(source, output, channel, rest=None, pulses=None, direction=None, fsr=None, *, axes=None):
    """Waliduje obie konfiguracje przed zapisaniem nowego katalogu."""
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    load_config(source)
    with Path(source).open("r", encoding="utf-8") as stream:
        raw = yaml.load(stream)
    joint = next(j for j in raw["joints"] if j["channel"] == channel)
    fw = raw["firmware"]
    if axes is not None:
        if len(axes) != 6:
            raise ValueError("Wymagane pomiary sześciu osi.")
        for item in raw["joints"]:
            i = item["channel"]
            item["rest"], fw["pulse_min_us"][i], fw["pulse_max_us"][i] = axes[i]
    if rest is not None:
        joint["rest"] = rest
    if pulses is not None:
        fw["pulse_min_us"][channel], fw["pulse_max_us"][channel] = pulses
    if direction is not None:
        raw["gripper"]["direction"] = direction
    if fsr is not None:
        fw["fsr_threshold"], fw["fsr_release"] = fsr
    with TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "config.yaml"
        with candidate.open("w", encoding="utf-8") as stream:
            yaml.dump(raw, stream)
        header = Path(tmp) / "config.h"
        sync_config(candidate, header)
        if output.exists():
            raise FileExistsError(output)
        Path(tmp).rename(output)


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

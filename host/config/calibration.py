"""Podgląd i zapis propozycji kalibracji. Bez połączenia z ramieniem."""

from pathlib import Path
from tempfile import TemporaryDirectory

from ruamel.yaml import YAML

from host.config import load_config
from host.config.header import sync_config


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

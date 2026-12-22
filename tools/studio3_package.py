"""Assemble the operator files beside the frozen binary."""

import json
import shutil

from studio3 import __version__
from studio3.release import INDEX, inventory

FILES = (
    "docs/33_platforma.md",
    "docs/platforma-730.svg",
    "docs/34_sprzet.md",
    "docs/35_pokaz.md",
    "docs/36_plyta.md",
    "docs/37_wydanie.md",
    "docs/38_statyka.md",
    "docs/39_dynamika.md",
    "docs/40_jenga.md",
    "docs/41_wieza.md",
    "docs/42_obserwacja.md",
    "docs/43_wznowienie.md",
    "docs/44_os_wiezy.md",
    "hardware/production/RA-P01-A.pdf",
    "hardware/production/RA-P01-A.dxf",
    "hardware/cad/platforma.scad",
    "firmware/arm_controller/arm_controller.ino",
    "firmware/arm_controller/arm_logic.h",
    "firmware/arm_controller/controller_config.h",
    "firmware/arm_controller/config.h",
)
COMMANDS = {"POKAZ": "--festival", "TRYB-CPU": "--cpu", "SPRAWDZ": "--verify"}


def assemble(root, windows):
    for name in FILES:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(name, target)
    if windows:
        for name, flags in COMMANDS.items():
            (root / (name + ".cmd")).write_bytes(
                f'@echo off\r\nstart "" /D "%~dp0." "%~dp0Studio3.exe" {flags}\r\n'.encode("ascii")
            )
    (root / "START.txt").write_text(
        f"Robot Arm Studio {__version__}\n\n"
        + (
            "Studio3.exe — normalny start\nPOKAZ.cmd — pokaz offline\n"
            "TRYB-CPU.cmd — start bez OpenGL\nSPRAWDZ.cmd — kontrola plików\n"
            if windows
            else "./Studio3 — start\nOpcje: --festival, --cpu, --verify\n"
        )
        + "\nInstrukcja: docs/37_wydanie.md\nPrzed użyciem USB przeczytaj docs/34_sprzet.md.\n",
        encoding="utf-8-sig",
    )
    files = inventory(root)
    (root / INDEX).write_text(json.dumps(dict(version=__version__, files=files), indent=2), encoding="utf8")
    return len(files)

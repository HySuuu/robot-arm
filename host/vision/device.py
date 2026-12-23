"""Stały identyfikator kamery. Numer kamery zmienia się po przełączeniu do innego gniazda USB."""

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys

QUERY = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "Get-CimInstance Win32_PnPEntity | Where-Object {$_.PNPClass -in 'Camera','Image'} "
    "| Select-Object DeviceID,Name | ConvertTo-Json -Compress"
)


@dataclass(frozen=True)
class Device:
    id: str = ""  # pusty, gdy nie da się go ustalić
    name: str = ""


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def linux(index, root=Path("/sys/class/video4linux")):
    node = root / f"video{index}"
    name = _read(node / "name")
    # Od węzła obrazu w górę do urządzenia USB, które ma idVendor i idProduct.
    folder = (node / "device").resolve()
    for parent in (folder, *folder.parents):
        vendor, product = _read(parent / "idVendor"), _read(parent / "idProduct")
        if vendor and product:
            return Device(":".join(filter(None, ("usb", vendor, product, _read(parent / "serial")))), name)
    return Device("", name)


def windows(text):
    """OpenCV nie podaje identyfikatora, więc pewny jest tylko jedyny aparat w systemie."""
    data = json.loads(text) if text.strip() else []
    items = data if isinstance(data, list) else [data]
    if len(items) == 1:
        return Device(str(items[0].get("DeviceID") or ""), str(items[0].get("Name") or ""))
    return Device()


def identify(index):
    try:
        if sys.platform == "win32":
            done = subprocess.run(
                ["powershell", "-NoProfile", "-Command", QUERY],
                capture_output=True, timeout=15, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return windows(done.stdout.decode("utf-8", "replace"))
        return linux(index)
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return Device()

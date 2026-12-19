"""Wykrywanie urządzeń i otwieranie portu szeregowego."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol

# Typowe VID/PID dla Maker Uno (CH340) i klonów/oryginałów Arduino Uno
KNOWN_ARDUINO_VIDS: frozenset[int] = frozenset({0x1A86, 0x2341, 0x2A03, 0x0403, 0x10C4})
ARDUINO_DESC_KEYWORDS: tuple[str, ...] = (
    "ch340",
    "ch341",
    "arduino",
    "maker uno",
    "usb-serial",
    "usb serial",
)


class SerialPortLike(Protocol):
    """Minimalny interfejs portu szeregowego zgodny z pyserial.Serial (ułatwia mockowanie)."""

    @property
    def in_waiting(self) -> int: ...

    def write(self, data: bytes) -> int | None: ...

    def read(self, size: int = 1) -> bytes: ...

    def flush(self) -> None: ...

    def close(self) -> None: ...


def _score_port(port_info: Any) -> int:
    score = 0
    vid = getattr(port_info, "vid", None)
    pid = getattr(port_info, "pid", None)
    desc = str(getattr(port_info, "description", "") or "").lower()
    hwid = str(getattr(port_info, "hwid", "") or "").lower()
    device = str(getattr(port_info, "device", "") or "").lower()

    if vid == 0x1A86 and pid == 0x7523:
        score += 100  # CH340 (Cytron Maker Uno)
    elif vid in KNOWN_ARDUINO_VIDS:
        score += 70

    for kw in ARDUINO_DESC_KEYWORDS:
        if kw in desc or kw in hwid:
            score += 30
            break

    if "ttyusb" in device or "ttyacm" in device:
        score += 15
    elif device.startswith("com") and device != "com1":
        score += 5
    return score


def list_serial_ports(ports_provider: Callable[[], Sequence[Any]] | None = None) -> list[str]:
    """Zwraca listę dostępnych portów szeregowych w formacie czytelnym dla użytkownika."""
    if ports_provider is None:
        from serial.tools import list_ports

        ports = list(list_ports.comports())
    else:
        ports = list(ports_provider())

    result: list[str] = []
    for p in ports:
        dev = str(getattr(p, "device", p))
        desc = str(getattr(p, "description", "") or "")
        result.append(f"{dev} ({desc})" if desc else dev)
    return result


def find_arduino_port(ports_provider: Callable[[], Sequence[Any]] | None = None) -> str | None:
    """Automatycznie wybiera najbardziej prawdopodobny port Maker Uno / Arduino."""
    if ports_provider is None:
        from serial.tools import list_ports

        ports = list(list_ports.comports())
    else:
        ports = list(ports_provider())

    if not ports:
        return None

    scored = sorted(
        ((_score_port(p), str(getattr(p, "device", ""))) for p in ports),
        key=lambda item: item[0],
        reverse=True,
    )
    best_score, best_device = scored[0]
    if best_score > 0 and best_device:
        return best_device
    if len(ports) == 1 and best_device and not _is_builtin_port(best_device):
        return best_device
    return None


def _is_builtin_port(device: str) -> bool:
    """Wbudowane porty płyty głównej (COM1, /dev/ttyS*) nigdy nie są Maker Uno."""
    dev = device.lower()
    return dev == "com1" or dev.startswith("/dev/ttys")


def _default_serial_factory(port: str, baudrate: int, timeout: float) -> SerialPortLike:
    import serial

    return serial.Serial(port=port, baudrate=baudrate, timeout=timeout, write_timeout=0.5)

"""Komunikacja szeregowa Laptop (Python) <-> Maker Uno (115200 8N1).

Specyfikacja protokołu: docs/06_software.md
  Laptop -> Arduino:
    <a0,a1,a2,a3,a4,a5>   kąty kanałów 0–5 (całkowite, 0–180)
    <H>                   pozycja spoczynkowa
    <S> / <R>             stop (ignoruj kąty) / wznów
    <P>                   odczyt pozycji i nacisku (POS a0,...,a5 F=123)
  Arduino -> Laptop:
    READY                 po sekwencyjnym starcie (otwarcie portu resetuje Uno)
    ERR <opis>            odrzucona ramka
    POS a0,...,a5 F=123   odpowiedź na <P>
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
import re
import time

POS_RE = re.compile(r"^POS\s+(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)(?:\s+F=(\d+))?$")


@dataclass(frozen=True)
class ArmStatus:
    """Sparsowana odpowiedź na komendę <P>."""

    angles: tuple[int, int, int, int, int, int]
    fsr: int | None
    timestamp: float


@dataclass(frozen=True)
class SerialEvent:
    """Zdarzenie odebrane z Arduino."""

    kind: str  # "ready" | "pos" | "error" | "other"
    raw: str
    message: str = ""
    status: ArmStatus | None = None


def parse_response(line: str, *, timestamp: float | None = None) -> SerialEvent | None:
    """Parsuje pojedynczą linię odebraną z Arduino."""
    text = line.strip()
    if not text:
        return None

    if text == "READY":
        return SerialEvent(kind="ready", raw=text)

    if text.startswith("ERR"):
        msg = text[3:].strip()
        return SerialEvent(kind="error", raw=text, message=msg or "unknown")

    m = POS_RE.match(text)
    if m is not None:
        angles = tuple(int(m.group(i)) for i in range(1, 7))
        fsr = int(m.group(7)) if m.group(7) is not None else None
        ts = time.monotonic() if timestamp is None else timestamp
        status = ArmStatus(
            angles=(angles[0], angles[1], angles[2], angles[3], angles[4], angles[5]),
            fsr=fsr,
            timestamp=ts,
        )
        return SerialEvent(kind="pos", raw=text, status=status)

    return SerialEvent(kind="other", raw=text, message=text)


def format_frame(
    angles: Sequence[float],
    limits: Sequence[tuple[float, float]] | None = None,
    *,
    precise: bool = False,
) -> str:
    """Q oznacza setne stopnia. Starsze sterowniki używają całych stopni."""
    if len(angles) != 6 or (limits is not None and len(limits) != 6):
        raise ValueError("Oczekiwano sześciu osi.")
    scale = 100 if precise else 1
    fields = []
    for i, angle in enumerate(angles):
        lo, hi = limits[i] if limits is not None else (0, 180)
        value = float(angle)
        if not math.isfinite(value) or not 0 <= lo <= hi <= 180:
            raise ValueError("Niepoprawny kąt lub zakres osi.")
        fields.append(str(round(max(lo, min(hi, value)) * scale)))
    return ("<Q" if precise else "<") + ",".join(fields) + ">"

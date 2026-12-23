"""Komunikacja szeregowa Laptop (Python) <-> Maker Uno (115200 8N1).

Specyfikacja protokołu: docs/06_software.md
  Laptop -> Arduino:
    <a0,a1,a2,a3,a4,a5>   kąty kanałów 0–5 (całkowite, 0–180)
    <H>                   pozycja spoczynkowa
    <S> / <R>             stop (ignoruj kąty) / wznów
    <P>                   odczyt pozycji i nacisku (POS a0,...,a5 F=123)
    <I>                   wersja protokołu i funkcje
    <N5A3C>               nowa sesja 5A3C, sterownik czeka na <R>
    <@5A3C0001:R*CRC4>    polecenie numer 0001 sesji 5A3C z sumą CRC-16
  Arduino -> Laptop:
    PROTO 2 01BF          wersja i maska funkcji, przed READY i po <I>
    READY                 po starcie (otwarcie portu resetuje Uno), serwa jeszcze bez impulsów
    ERR <opis>            odrzucona ramka
    POS a0,...,a5 F=123   odpowiedź na <P>
    SESSION 5A3C          potwierdzenie <N5A3C>
    ACK #0001             przyjęte polecenie 0001. Numer mają też POS, JOG i ERR
"""

from __future__ import annotations

import binascii
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntFlag
import math
import re
import time

POS_RE = re.compile(r"^POS\s+(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)(?:\s+F=(\d+))?$")


class Feature(IntFlag):
    """Bity maski z wiersza PROTO. Nowe bity dopisuj na końcu."""

    ARMING = 1  # ruch po starcie wymaga <R>
    SESSION = 2  # <N....> i ramki <@...> z CRC
    ACK = 4  # numer żądania w odpowiedzi
    PRECISE = 8  # kąty Q w setnych stopnia
    JOG = 16  # kroki serwisowe <A> i <J..>
    FAULT_LATCH = 32  # ERR PWM na każdą ramkę do resetu
    MEASURED = 64  # zarezerwowane: pomiar położenia wałów
    PULSES_ON_ARM = 128  # po resecie brak impulsów do pierwszego <R>
    HOLD_ON_LOSS = 256  # po utracie łączności zatrzymanie zamiast powrotu


SUPPORTED = 2  # najwyższa wersja protokołu znana temu programowi


@dataclass(frozen=True)
class Firmware:
    """Wersja 1 oznacza sterownik bez wiersza PROTO."""

    version: int = 1
    features: Feature = Feature(0)

    @property
    def supported(self) -> bool:
        return self.version <= SUPPORTED

    def __str__(self) -> str:
        if self.version == 1:
            return "protokół 1 (bez numerów poleceń)"
        return f"protokół {self.version}" + ("" if self.supported else " (nieobsługiwany)")


@dataclass(frozen=True)
class ArmStatus:
    """Odpowiedź na <P>. Uno zna tylko kąty, które samo wysyła do serw."""

    commanded: tuple[int, int, int, int, int, int]
    fsr: int | None
    timestamp: float
    # Kąt wału z czujnika. Żaden obsługiwany firmware go nie podaje.
    measured: tuple[float, ...] | None = None

    @property
    def angles(self) -> tuple[int, int, int, int, int, int]:
        """Dotychczasowa nazwa ``commanded``."""
        return self.commanded


@dataclass(frozen=True)
class SerialEvent:
    """Zdarzenie odebrane z Arduino."""

    kind: str  # "ready" | "proto" | "pos" | "session" | "ack" | "error" | "other"
    raw: str
    message: str = ""
    status: ArmStatus | None = None
    request: int | None = None  # numer polecenia, którego dotyczy odpowiedź
    firmware: Firmware | None = None


def parse_response(line: str, *, timestamp: float | None = None) -> SerialEvent | None:
    """Parsuje pojedynczą linię odebraną z Arduino."""
    text = line.strip()
    if not text:
        return None

    request = None
    if m := re.fullmatch(r"(.*\S) #([0-9A-F]{4})", text):
        text, request = m.group(1), int(m.group(2), 16)

    if text == "READY":
        return SerialEvent(kind="ready", raw=text)

    if m := re.fullmatch(r"PROTO (\d{1,3}) ([0-9A-F]{4})", text):
        firmware = Firmware(max(1, int(m.group(1))), Feature(int(m.group(2), 16)))
        return SerialEvent(kind="proto", raw=text, request=request, firmware=firmware)

    if text == "ACK":
        return SerialEvent(kind="ack", raw=text, request=request)

    if text.startswith("ERR"):
        msg = text[3:].strip()
        return SerialEvent(kind="error", raw=text, message=msg or "unknown", request=request)

    if re.fullmatch(r"SESSION [0-9A-F]{4}", text):
        return SerialEvent(kind="session", raw=text, message=text[-4:])

    m = POS_RE.match(text)
    if m is not None:
        angles = tuple(int(m.group(i)) for i in range(1, 7))
        fsr = int(m.group(7)) if m.group(7) is not None else None
        ts = time.monotonic() if timestamp is None else timestamp
        status = ArmStatus(
            commanded=(angles[0], angles[1], angles[2], angles[3], angles[4], angles[5]),
            fsr=fsr,
            timestamp=ts,
        )
        return SerialEvent(kind="pos", raw=text, status=status, request=request)

    return SerialEvent(kind="other", raw=text, message=text, request=request)


def numbered(packet: str, session: int, sequence: int) -> str:
    """Dodaje sesję, numer i CRC, np. ``<R>`` -> ``<@5A3C0001:R*....>``."""
    if not 1 <= session <= 0xFFFF or not packet.startswith("<") or not packet.endswith(">"):
        raise ValueError("Niepoprawna sesja lub ramka.")
    body = f"@{session:04X}{sequence & 0xFFFF:04X}:{packet[1:-1]}"
    return f"<{body}*{binascii.crc_hqx(body.encode('ascii'), 0xFFFF):04X}>"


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

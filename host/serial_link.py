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

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import re
import time
from types import TracebackType
from typing import Any, Protocol, Self

from host.config import AppConfig

POS_RE = re.compile(
    r"^POS\s+(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)(?:\s+F=(\d+))?$"
)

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


class SerialLink:
    """Zarządza połączeniem szeregowym z firmware arm_controller."""

    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 115200,
        *,
        ready_timeout: float = 5.0,
        limits: Sequence[tuple[float, float]] | None = None,
        serial_factory: Callable[[str, int, float], SerialPortLike] | None = None,
        ports_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> None:
        self.requested_port = port
        self.port_name: str | None = None
        self.baudrate = int(baudrate)
        self.ready_timeout = float(ready_timeout)
        self.limits = list(limits) if limits is not None else None
        self._serial_factory = serial_factory or _default_serial_factory
        self._ports_provider = ports_provider

        self._ser: SerialPortLike | None = None
        self._rx_buf = bytearray()
        self.connected = False
        self.ready = False
        self.stopped = False
        self.last_status: ArmStatus | None = None
        self.last_error: str | None = None
        self.error_count = 0
        self.ever_connected = False
        self.lost_reported = False
        self.interlock = False
        self.pwm_fault = False
        self._pending_until = None
        self._last_reconnect_try = float("-inf")

    @classmethod
    def from_config(
        cls,
        cfg: AppConfig,
        *,
        port: str | None = None,
        baudrate: int | None = None,
        ready_timeout: float = 5.0,
        serial_factory: Callable[[str, int, float], SerialPortLike] | None = None,
        ports_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> SerialLink:
        eff_port = port if port is not None else cfg.serial.port
        eff_baud = baudrate if baudrate is not None else cfg.serial.baudrate
        return cls(
            port=eff_port,
            baudrate=eff_baud,
            ready_timeout=ready_timeout,
            limits=cfg.joint_limits,
            serial_factory=serial_factory,
            ports_provider=ports_provider,
        )

    def __enter__(self) -> Self:
        self.connect()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close(go_home=True)

    def _resolve_port_name(self) -> str:
        if self.requested_port and self.requested_port.lower() != "auto":
            return self.requested_port
        detected = find_arduino_port(self._ports_provider)
        if detected is None:
            avail = list_serial_ports(self._ports_provider)
            avail_txt = ", ".join(avail) if avail else "brak wykrytych portów"
            raise RuntimeError(
                f"Nie wykryto portu Maker Uno / Arduino ({avail_txt}). "
                "Podaj port jawnie przez --port (np. --port COM3)."
            )
        return detected

    def connect(self, *, wait_for_ready: bool = True) -> None:
        """Otwiera port szeregowy i opcjonalnie czeka na komunikat READY z Uno."""
        if self.connected:
            return
        if self.pwm_fault:
            raise RuntimeError("Błąd PWM. Sprawdź sprzęt i ponownie uruchom program.")
        self.port_name = self._resolve_port_name()
        self._rx_buf.clear()
        self.ready = False
        self.last_status = None
        self.last_error = None
        self._ser = self._serial_factory(self.port_name, self.baudrate, 0.05)
        self.connected = True

        if wait_for_ready:
            try:
                self.wait_ready(self.ready_timeout)
            except BaseException:
                self.close(go_home=False)
                raise
        if self.stopped and not self.send_stop():
            self.close(go_home=False)
            raise OSError("Nie udało się ponowić STOP po połączeniu.")
        self.ever_connected = True

    def try_reconnect(self, *, min_interval_s: float = 2.0) -> bool:
        """Jedna iteracja uzgadniania READY. Wywoływana z pętli obrazu."""
        if self.pwm_fault:
            return False
        if self.connected:
            return True
        now = time.monotonic()
        try:
            if self._pending_until is None:
                if now - self._last_reconnect_try < min_interval_s:
                    return False
                self.close(go_home=False)
                self._last_reconnect_try = now
                self.interlock = self.stopped = True
                self.port_name = self._resolve_port_name()
                self._rx_buf.clear()
                self._ser = self._serial_factory(self.port_name, self.baudrate, 0.05)
                self._pending_until = now + self.ready_timeout
            if now >= self._pending_until:
                raise TimeoutError("Brak READY po odzyskaniu USB")
            events = self.poll_responses()
            if not any(ev.kind == "ready" for ev in events):
                if self._pending_until is None:
                    self.close(go_home=False)
                return False
            self._pending_until = None
            self.connected = True
            if not self.send_stop():
                raise OSError("Nie udało się ponowić STOP")
            self.last_error = None
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            self.close(go_home=False)
            self.last_error = f"Ponowne łączenie nieudane: {exc}"
            return False

    def _lost(self):
        self.ready = self.connected = False
        self.last_status = self._pending_until = None
        self.stopped = self.interlock = True

    def wait_ready(self, timeout_s: float | None = None) -> None:
        """Czeka na linię ``READY`` po starcie/resecie Maker Uno."""
        if not self.connected or self._ser is None:
            raise RuntimeError("Port szeregowy nie jest otwarty.")
        deadline = time.monotonic() + (
            self.ready_timeout if timeout_s is None else float(timeout_s)
        )
        while time.monotonic() < deadline:
            events = self.poll_responses(read_blocking_fallback=True)
            if not self.connected:
                raise OSError(self.last_error)
            for ev in events:
                if ev.kind == "ready":
                    self.ready = True
                    return
            time.sleep(0.01)
        raise TimeoutError(
            f"Nie otrzymano READY z portu {self.port_name} w ciągu "
            f"{self.ready_timeout if timeout_s is None else timeout_s:.1f} s."
        )

    def _write_line(self, payload: str) -> bool:
        if not self.connected or self._ser is None:
            return False
        data = (payload.rstrip("\r\n") + "\n").encode("ascii")
        try:
            if self._ser.write(data) != len(data):
                raise OSError("Niepełny zapis do portu")
            return True
        except (OSError, ValueError) as exc:  # serial.SerialException dziedziczy po OSError
            self._lost()
            self.last_error = f"Błąd zapisu serial: {exc}"
            self.error_count += 1
            return False

    def send_frame(self, packet: str) -> bool:
        """Wysyła gotową ramkę ``<a0,a1,a2,a3,a4,a5>`` (pomija w stanie STOP)."""
        if self.stopped:
            return False
        return self._write_line(packet)

    def send_angles(
        self,
        angles: Sequence[float],
        limits: Sequence[tuple[float, float]] | None = None,
    ) -> bool:
        """Przycina 6 kątów do limitów i wysyła ramkę ``<a0,a1,a2,a3,a4,a5>``."""
        eff_limits = self.limits if limits is None else limits
        if eff_limits is not None:
            if len(angles) != len(eff_limits):
                raise ValueError(
                    f"Liczba kątów ({len(angles)}) różni się od liczby limitów ({len(eff_limits)})."
                )
            vals = [
                int(max(0, min(180, round(max(lo, min(hi, float(a)))))))
                for a, (lo, hi) in zip(angles, eff_limits)
            ]
        else:
            vals = [int(max(0, min(180, round(float(a))))) for a in angles]
        packet = "<" + ",".join(str(v) for v in vals) + ">"
        return self.send_frame(packet)

    def send_home(self) -> bool:
        """Wysyła komendę powrotu do pozycji spoczynkowej ``<H>``."""
        return not self.stopped and self._write_line("<H>")

    def send_stop(self) -> bool:
        """Wysyła komendę zatrzymania ``<S>`` (zamraża ruch i blokuje wysyłkę kątów)."""
        # Żądanie pozostaje aktywne także przy przerwanym USB.
        self.stopped = True
        return self._write_line("<S>")

    def send_resume(self) -> bool:
        """Wysyła komendę wznowienia ``<R>``."""
        ok = self._write_line("<R>")
        if ok:
            self.stopped = self.interlock = False
        return ok

    def request_status(self) -> bool:
        """Nieblokująco wysyła zapytanie ``<P>`` (odpowiedź zbierze ``poll_responses``)."""
        return self._write_line("<P>")

    def query_status(self, timeout_s: float = 0.3) -> ArmStatus | None:
        """Wysyła ``<P>`` i czeka do ``timeout_s`` na odpowiedź ``POS ...``."""
        if not self.request_status():
            return None
        deadline = time.monotonic() + float(timeout_s)
        while time.monotonic() < deadline:
            events = self.poll_responses(read_blocking_fallback=True)
            for ev in events:
                if ev.kind == "pos" and ev.status is not None:
                    return ev.status
            time.sleep(0.005)
        return None

    def poll_responses(self, *, read_blocking_fallback: bool = False) -> list[SerialEvent]:
        """Odczytuje wszystkie dostępne linie z bufora portu bez blokowania pętli wizji."""
        if self._ser is None or (not self.connected and self._pending_until is None):
            return []

        try:
            waiting = int(self._ser.in_waiting)
            if waiting > 0:
                chunk = self._ser.read(waiting)
            elif read_blocking_fallback:
                chunk = self._ser.read(1)
            else:
                chunk = b""
        except (OSError, ValueError) as exc:  # serial.SerialException dziedziczy po OSError
            self._lost()
            self.last_error = f"Błąd odczytu serial: {exc}"
            self.error_count += 1
            return []

        if chunk:
            self._rx_buf.extend(chunk)

        events: list[SerialEvent] = []
        while b"\n" in self._rx_buf:
            idx = self._rx_buf.index(b"\n")
            raw_line = bytes(self._rx_buf[:idx]).decode("ascii", errors="replace")
            del self._rx_buf[: idx + 1]
            ev = parse_response(raw_line)
            if ev is None:
                continue
            if ev.kind == "ready":
                if self.ready:
                    self.interlock = True
                    self.last_status = None
                    if self.connected and not self.send_stop():
                        break
                self.ready = True
            elif ev.kind == "pos" and ev.status is not None:
                self.last_status = ev.status
            elif ev.kind == "error":
                if ev.raw == "ERR PWM":
                    self.pwm_fault = True
                    self._lost()
                    self.last_error = ev.raw
                    self.error_count += 1
                    return [ev]
                self.last_error = ev.raw
                self.error_count += 1
            events.append(ev)

        # Zabezpieczenie przed nieograniczonym wzrostem bufora przy urwanej linii
        if len(self._rx_buf) > 1024:
            self._rx_buf.clear()

        return events

    def close(self, *, go_home: bool = True) -> None:
        """Bezpiecznie zamyka połączenie (opcjonalnie odsyłając ramię na <H>)."""
        self.ready = False
        self._pending_until = self.last_status = None
        if self._ser is None:
            self.connected = False
            return
        if self.connected and go_home:
            if self.stopped:
                print("[SERIAL] Ramię pozostaje w stanie STOP (<S>) – nie wysyłam <H>.")
            else:
                self.send_home()
                try:
                    self._ser.flush()
                except (OSError, ValueError) as exc:
                    self.last_error = f"Błąd flush serial: {exc}"
        try:
            self._ser.close()
        except (OSError, ValueError) as exc:
            self.last_error = f"Błąd zamykania serial: {exc}"
        self._ser = None
        self.connected = False

"""Cykl życia połączenia, blokady ruchu i obsługa bufora odbiorczego."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import time
from types import TracebackType
from typing import Any, Self

from host.config import AppConfig
from host.serial_link.ports import (
    SerialPortLike,
    _default_serial_factory,
    find_arduino_port,
    list_serial_ports,
)
from host.serial_link.protocol import ArmStatus, SerialEvent, format_frame, parse_response


class SerialLink:
    """Zarządza połączeniem szeregowym z firmware arm_controller."""

    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 115200,
        *,
        precise: bool = False,
        ready_timeout: float = 5.0,
        limits: Sequence[tuple[float, float]] | None = None,
        serial_factory: Callable[[str, int, float], SerialPortLike] | None = None,
        ports_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> None:
        self.precise = precise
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
            precise=cfg.serial.precise_angles,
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
        deadline = time.monotonic() + (self.ready_timeout if timeout_s is None else float(timeout_s))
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
        return self.send_frame(format_frame(angles, limits=eff_limits, precise=self.precise))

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

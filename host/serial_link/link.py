"""Cykl życia połączenia, blokady ruchu i obsługa bufora odbiorczego."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import secrets
import time
from types import TracebackType
from typing import Any, Self
import uuid

from host.config import AppConfig
from host.serial_link.ports import (
    SerialPortLike,
    _default_serial_factory,
    find_arduino_port,
    list_serial_ports,
)
from host.serial_link.protocol import (
    ArmStatus,
    Feature,
    Firmware,
    SerialEvent,
    format_frame,
    numbered,
    parse_response,
)

REPLY_S = 0.5  # czas na SESSION oraz na odpowiedź z numerem polecenia


class SerialLink:
    """Zarządza połączeniem szeregowym z firmware arm_controller."""

    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 115200,
        *,
        precise: bool = False,
        numbered_commands: bool = False,
        ready_timeout: float = 5.0,
        journal: Any = None,
        limits: Sequence[tuple[float, float]] | None = None,
        serial_factory: Callable[[str, int, float], SerialPortLike] | None = None,
        ports_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> None:
        self.precise = precise
        self.numbered_commands = numbered_commands
        self.journal = journal  # host.serial_link.journal.Journal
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
        self.stopped = False  # connect() ustawia STOP, ruch dopiero po send_resume()
        self.last_status: ArmStatus | None = None
        self.last_error: str | None = None
        self.error_count = 0
        self.ever_connected = False
        self.lost_reported = False
        self.interlock = False
        self.pwm_fault = False
        self._pending_until = None
        self.session: int | None = None  # potwierdzona przez firmware
        self._offered: int | None = None
        self._hello_until = 0.0
        self._sequence = 0
        self._last_session: int | None = None
        self.connection_id: str | None = None  # jedno otwarcie portu
        self.firmware = Firmware()
        self._announced: Firmware | None = None  # PROTO odebrane przed READY
        self._pending: dict[int, tuple[str, float]] = {}
        self.unanswered = 0
        self.latency_s: float | None = None
        self.stop_confirmed = False
        self.awaiting_operator = False  # ponowne otwarcie portu wymaga send_resume()
        self._last_reconnect_try = float("-inf")

    @classmethod
    def from_config(
        cls,
        cfg: AppConfig,
        *,
        port: str | None = None,
        baudrate: int | None = None,
        ready_timeout: float = 5.0,
        journal: Any = None,
        serial_factory: Callable[[str, int, float], SerialPortLike] | None = None,
        ports_provider: Callable[[], Sequence[Any]] | None = None,
    ) -> SerialLink:
        eff_port = port if port is not None else cfg.serial.port
        eff_baud = baudrate if baudrate is not None else cfg.serial.baudrate
        return cls(
            port=eff_port,
            baudrate=eff_baud,
            ready_timeout=ready_timeout,
            journal=journal,
            limits=cfg.joint_limits,
            precise=cfg.serial.precise_angles,
            numbered_commands=cfg.serial.numbered_commands,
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
        """Otwiera port i opcjonalnie czeka na READY. Ruch wymaga potem send_resume()."""
        if self.connected:
            return
        if self.pwm_fault:
            raise RuntimeError("Błąd PWM. Sprawdź sprzęt i ponownie uruchom program.")
        self.port_name = self._resolve_port_name()
        self._rx_buf.clear()
        self.ready = False
        self.last_status = None
        self.last_error = None
        self.stopped = self.interlock = True
        self._begin_connection()
        self.connected = True

        if wait_for_ready:
            try:
                self.wait_ready(self.ready_timeout)
            except BaseException:
                self.close(go_home=False)
                raise
            # STOP i sesję wysłała już obsługa READY w poll_responses().
            while self.connected and self.negotiating:
                self.poll_responses(read_blocking_fallback=True)
                time.sleep(0.005)
        else:
            self.send_stop()
        if not self.connected:
            self.close(go_home=False)
            raise OSError("Nie udało się wysłać STOP po połączeniu.")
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
                if self.awaiting_operator:
                    return False
                if now - self._last_reconnect_try < min_interval_s:
                    return False
                self.close(go_home=False)
                self._last_reconnect_try = now
                self.interlock = self.stopped = True
                self.port_name = self._resolve_port_name()
                self._rx_buf.clear()
                self._begin_connection()
                self._pending_until = now + self.ready_timeout
            if now >= self._pending_until:
                self._note("timeout", polecenie="READY")
                raise TimeoutError("Brak READY po odzyskaniu USB")
            events = self.poll_responses()
            if not any(ev.kind == "ready" for ev in events):
                if self._pending_until is None:
                    self.close(go_home=False)
                return False
            self._pending_until = None
            self.connected = True
            if not self.send_stop() or not self._open_session():
                raise OSError("Nie udało się ponowić STOP")
            self.last_error = None
            return True
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            self.close(go_home=False)
            self.last_error = f"Ponowne łączenie nieudane: {exc}"
            return False

    def _begin_connection(self) -> None:
        self.connection_id = uuid.uuid4().hex
        self.awaiting_operator = False
        self.session = self._offered = self._announced = None
        self.firmware = Firmware()
        self._pending.clear()
        self._ser = self._serial_factory(self.port_name, self.baudrate, 0.05)
        self._note("otwarcie", port=self.port_name)

    def _lost(self):
        # Otwarcie portu zwykle resetuje Uno, a reset odcina impulsy i ramię może opaść.
        self.awaiting_operator = Feature.PULSES_ON_ARM in self.firmware.features
        self._note("utrata")
        self.ready = self.connected = False
        self.last_status = self._pending_until = None
        self.session = self._offered = None
        self.stopped = self.interlock = True

    def _open_session(self) -> bool:
        """Proponuje nową sesję. Ramki z poprzedniej firmware odrzuci jako ERR session."""
        self.session = self._offered = None
        self._pending.clear()
        if not self._needs_session:
            return True
        while (offered := 1 + secrets.randbelow(0xFFFF)) == self._last_session:
            pass
        self._offered = self._last_session = offered
        self._sequence = 0
        self._hello_until = time.monotonic() + REPLY_S
        return self._write_line(f"<N{offered:04X}>")

    @property
    def _needs_session(self) -> bool:
        fw = self.firmware
        return self.numbered_commands and fw.supported and Feature.SESSION in fw.features

    @property
    def negotiating(self) -> bool:
        """Czeka na SESSION. Bez odpowiedzi ruch pozostaje zablokowany."""
        if self._offered is not None and time.monotonic() >= self._hello_until:
            self._offered = None
            self.last_error = "Brak potwierdzenia sesji"
            self._note("timeout", polecenie="N")
        return self._offered is not None

    def _write_command(self, packet: str) -> bool:
        """Wysyła polecenie, w otwartej sesji z numerem i sumą kontrolną."""
        if self.session is None:
            return self._write_line(packet)
        packet = packet.strip()
        self._sequence = (self._sequence + 1) & 0xFFFF
        if not self._write_line(numbered(packet, self.session, self._sequence)):
            return False
        if Feature.ACK in self.firmware.features:
            self._pending[self._sequence] = (packet, time.monotonic())
        return True

    def _confirm(self, request: int | None) -> None:
        """Odpowiedź z numerem zamyka dokładnie jedno oczekujące polecenie."""
        sent = self._pending.pop(request, None) if request is not None else None
        if sent is not None:
            self.latency_s = time.monotonic() - sent[1]
            if sent[0] == "<S>":
                self.stop_confirmed = True

    def _check_pending(self) -> None:
        now = time.monotonic()
        late = [n for n, (_, sent) in self._pending.items() if now - sent > REPLY_S]
        for number in late:
            packet, _ = self._pending.pop(number)
            self.unanswered += 1
            self._note("timeout", polecenie=packet, numer=f"{number:04X}")
            if packet == "<S>" and self.stopped and not self.stop_confirmed:
                self.last_error = "STOP bez potwierdzenia, ponawiam"
                self.send_stop()

    def _note(self, event: str, **fields) -> None:
        if self.journal is not None:
            self.journal.write(event, polaczenie=self.connection_id, **fields)

    def _relock(self) -> bool:
        self.interlock = True
        return self.send_stop() and self._open_session()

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
        self._note("timeout", polecenie="READY")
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
            self._note("tx", ramka=payload.strip())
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
        if packet.startswith("<Q") and not self._accepts_precise:
            self.last_error = "Firmware nie przyjmuje ramek Q"
            return False
        return self._write_command(packet)

    @property
    def _accepts_precise(self) -> bool:
        # Wersja 1 nie podaje funkcji, tam decyduje serial.precise_angles.
        return self.firmware.version == 1 or Feature.PRECISE in self.firmware.features

    def send_angles(
        self,
        angles: Sequence[float],
        limits: Sequence[tuple[float, float]] | None = None,
    ) -> bool:
        """Przycina 6 kątów do limitów i wysyła ramkę ``<a0,a1,a2,a3,a4,a5>``."""
        eff_limits = self.limits if limits is None else limits
        return self.send_frame(
            format_frame(angles, limits=eff_limits, precise=self.precise and self._accepts_precise)
        )

    def send_home(self) -> bool:
        """Wysyła komendę powrotu do pozycji spoczynkowej ``<H>``."""
        return not self.stopped and self._write_command("<H>")

    def send_stop(self) -> bool:
        """Wysyła komendę zatrzymania ``<S>`` (zamraża ruch i blokuje wysyłkę kątów)."""
        # Żądanie pozostaje aktywne także przy przerwanym USB.
        self.stopped = True
        self.stop_confirmed = False
        # Krótka ramka działa w każdym stanie. Druga, z numerem, daje potwierdzenie.
        return self._write_line("<S>") and (self.session is None or self._write_command("<S>"))

    def send_resume(self) -> bool:
        """Uzbraja lub wznawia ruch (``<R>``). Wywołuj tylko na polecenie operatora.

        Po utracie portu pierwsze wywołanie zezwala tylko na ponowne połączenie.
        """
        if not self.connected and self.awaiting_operator:
            self.awaiting_operator = False
            return False
        if not self.firmware.supported:
            self.last_error = f"Zaktualizuj program: {self.firmware}"
            return False
        if self.negotiating:
            return False
        if self._needs_session and self.session is None:
            self._open_session()  # kolejna próba, uzbrojenie dopiero po potwierdzeniu
            return False
        ok = self._write_command("<R>")
        if ok:
            self.stopped = self.interlock = False
        return ok

    def request_status(self) -> bool:
        """Nieblokująco wysyła zapytanie ``<P>`` (odpowiedź zbierze ``poll_responses``)."""
        return self._write_command("<P>")

    def query_status(self, timeout_s: float = 0.3) -> ArmStatus | None:
        """Wysyła ``<P>`` i czeka do ``timeout_s`` na odpowiedź ``POS ...``."""
        if not self.request_status():
            return None
        request = self._sequence if self._pending else None
        deadline = time.monotonic() + float(timeout_s)
        while time.monotonic() < deadline:
            events = self.poll_responses(read_blocking_fallback=True)
            for ev in events:
                if ev.kind == "pos" and ev.request == request and ev.status is not None:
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
            self._note("rx", ramka=raw_line.strip())
            self._confirm(ev.request)
            if ev.kind == "proto" and ev.firmware is not None:
                self._announced = ev.firmware
            elif ev.kind == "ready":
                # Bez PROTO przed READY sterownik ma protokół 1.
                self.firmware, self._announced = self._announced or Firmware(), None
                self._note("reset" if self.ready else "gotowy", protokol=self.firmware.version)
                self.last_status = None
                # Starszy firmware po READY przyjmuje ruch od razu, dlatego STOP idzie zawsze.
                if self.connected and not self._relock():
                    break
                self.ready = True
            elif ev.kind == "pos" and ev.status is not None:
                self.last_status = ev.status
            elif ev.kind == "session":
                if self._offered is not None and int(ev.message, 16) == self._offered:
                    self.session, self._offered = self._offered, None
            elif ev.kind == "error":
                if ev.raw == "ERR PWM":
                    self.pwm_fault = True
                    self._lost()
                    self.last_error = ev.raw
                    self.error_count += 1
                    return [ev]
                self.last_error = ev.raw
                self.error_count += 1
                if ev.raw in ("ERR arm", "ERR stop", "ERR session") and self.connected and not self.interlock:
                    # Sterownik stracił łączność albo został zresetowany bez READY.
                    self._relock()
            events.append(ev)

        # Zabezpieczenie przed nieograniczonym wzrostem bufora przy urwanej linii
        if len(self._rx_buf) > 1024:
            self._rx_buf.clear()

        if self.connected:
            self._check_pending()
        return events

    def _wait_still(self, limit_s: float = 6.0) -> None:
        """Podtrzymuje łączność do końca ruchu. Bez niej sterownik zatrzyma się w połowie drogi."""
        if Feature.HOLD_ON_LOSS not in self.firmware.features:
            return
        previous = None
        deadline = time.monotonic() + limit_s
        while time.monotonic() < deadline and self.connected and not self.stopped:
            status = self.query_status()
            if status is None or status.commanded == previous:
                return
            previous = status.commanded
            time.sleep(0.2)

    def close(self, *, go_home: bool = True) -> None:
        """Bezpiecznie zamyka połączenie (opcjonalnie odsyłając ramię na <H>)."""
        self.ready = False
        self._pending_until = self.last_status = self._offered = None
        self._pending.clear()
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
                    self._wait_still()
                except (OSError, ValueError) as exc:
                    self.last_error = f"Błąd flush serial: {exc}"
                except BaseException:
                    self.send_stop()
                    self._ser.close()
                    raise
        try:
            self._ser.close()
        except (OSError, ValueError) as exc:
            self.last_error = f"Błąd zamykania serial: {exc}"
        self._note("zamkniecie", blad=self.last_error)
        self._ser = None
        self.connected = False

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from host.config import load_config
from host.main import run_replay, save_recorded_landmarks
from host.serial_link import (
    SerialLink,
    find_arduino_port,
    list_serial_ports,
    parse_response,
)


class MockArduinoPort:
    """Symuluje port pyserial.Serial z kolejką bajtów RX/TX i reakcją na <P>."""

    def __init__(
        self,
        initial_rx: bytes = b"READY\r\n",
        *,
        auto_reply_pos: str | None = "POS 90,75,110,90,90,90 F=185\r\n",
        fail_on_write: bool = False,
    ) -> None:
        self._rx = bytearray(initial_rx)
        self.tx_lines: list[str] = []
        self.auto_reply_pos = auto_reply_pos
        self.fail_on_write = fail_on_write
        self.closed = False
        self.flushed = False

    def push_rx(self, data: bytes) -> None:
        self._rx.extend(data)

    @property
    def in_waiting(self) -> int:
        return len(self._rx)

    def write(self, data: bytes) -> int:
        if self.fail_on_write:
            raise OSError("Urządzenie zostało odłączone")
        text = data.decode("ascii")
        for line in text.splitlines():
            self.tx_lines.append(line)
            if line == "<P>" and self.auto_reply_pos is not None:
                self._rx.extend(self.auto_reply_pos.encode("ascii"))
        return len(data)

    def read(self, size: int = 1) -> bytes:
        if not self._rx:
            return b""
        n = min(size, len(self._rx))
        out = bytes(self._rx[:n])
        del self._rx[:n]
        return out

    def flush(self) -> None:
        self.flushed = True

    def close(self) -> None:
        self.closed = True


@dataclass
class _FakePortInfo:
    device: str
    description: str = ""
    hwid: str = ""
    vid: int | None = None
    pid: int | None = None


def _make_hand(x_wrist: float = 0.5, y_wrist: float = 0.5) -> np.ndarray:
    lm = np.zeros((21, 3), dtype=np.float32)
    lm[0] = [x_wrist, y_wrist, 0.0]
    lm[9] = [x_wrist, y_wrist - 0.15, 0.0]
    lm[5] = [x_wrist - 0.05, y_wrist - 0.13, 0.0]
    lm[17] = [x_wrist + 0.05, y_wrist - 0.13, 0.0]
    for pip_idx, tip_idx in ((6, 8), (10, 12), (14, 16), (18, 20)):
        lm[pip_idx] = [x_wrist, y_wrist - 0.17, 0.0]
        lm[tip_idx] = [x_wrist, y_wrist - 0.30, 0.0]
    return lm


def test_parse_response_variants():
    assert parse_response("") is None
    assert parse_response("   \r\n") is None

    ev_ready = parse_response("READY\r\n")
    assert ev_ready is not None and ev_ready.kind == "ready"

    ev_pos = parse_response("POS 90,75,110,88,92,47 F=245\r\n", timestamp=12.5)
    assert ev_pos is not None and ev_pos.kind == "pos" and ev_pos.status is not None
    assert ev_pos.status.angles == (90, 75, 110, 88, 92, 47)
    assert ev_pos.status.fsr == 245
    assert ev_pos.status.timestamp == 12.5

    ev_pos_no_fsr = parse_response("POS 10,20,30,40,50,60")
    assert ev_pos_no_fsr is not None and ev_pos_no_fsr.status is not None
    assert ev_pos_no_fsr.status.angles == (10, 20, 30, 40, 50, 60)
    assert ev_pos_no_fsr.status.fsr is None

    ev_err = parse_response("ERR range")
    assert ev_err is not None and ev_err.kind == "error" and ev_err.message == "range"

    ev_other = parse_response("DEBUG boot")
    assert ev_other is not None and ev_other.kind == "other"


def test_find_arduino_port_prefers_ch340_maker_uno():
    ports = [
        _FakePortInfo(device="COM1", description="Communications Port"),
        _FakePortInfo(
            device="COM7",
            description="USB-SERIAL CH340 (COM7)",
            hwid="USB VID:PID=1A86:7523",
            vid=0x1A86,
            pid=0x7523,
        ),
    ]
    assert find_arduino_port(lambda: ports) == "COM7"
    assert list_serial_ports(lambda: ports) == [
        "COM1 (Communications Port)",
        "COM7 (USB-SERIAL CH340 (COM7))",
    ]
    assert find_arduino_port(list) is None
    # Jedyny port to wbudowany COM1 / ttyS0 -> nie zgadujemy (wcześniej wybierany na ślepo)
    assert find_arduino_port(lambda: [_FakePortInfo(device="/dev/ttyS0", description="n/a")]) is None
    assert (
        find_arduino_port(lambda: [_FakePortInfo(device="COM1", description="Communications Port")]) is None
    )
    # Jedyny nieznany port USB jest nadal wybierany
    assert find_arduino_port(lambda: [_FakePortInfo(device="COM4", description="USB")]) == "COM4"


def test_connect_wait_ready_and_timeout():
    mock_port = MockArduinoPort(initial_rx=b"\r\nboot...\r\nREADY\r\n")
    link = SerialLink(
        port="COM5",
        ready_timeout=0.5,
        serial_factory=lambda p, b, t: mock_port,
    )
    link.connect()
    assert link.connected is True
    assert link.ready is True
    # Po połączeniu obowiązuje STOP, ruch i <H> wymagają uzbrojenia
    assert link.stopped and mock_port.tx_lines == ["<S>"]
    assert link.send_resume()
    link.close(go_home=True)
    assert mock_port.tx_lines == ["<S>", "<R>", "<H>"]
    assert mock_port.closed is True

    # Brak READY -> TimeoutError i zamknięcie portu
    silent_port = MockArduinoPort(initial_rx=b"")
    link_timeout = SerialLink(
        port="COM5",
        ready_timeout=0.05,
        serial_factory=lambda p, b, t: silent_port,
    )
    with pytest.raises(TimeoutError):
        link_timeout.connect()
    assert silent_port.closed is True
    assert link_timeout.connected is False


def test_commands_clamping_stop_resume_and_status_query():
    cfg = load_config()
    mock_port = MockArduinoPort(
        initial_rx=b"READY\r\n",
        auto_reply_pos="POS 90,75,110,90,90,47 F=260\r\n",
    )
    with SerialLink.from_config(
        cfg,
        port="COM3",
        ready_timeout=0.5,
        serial_factory=lambda p, b, t: mock_port,
    ) as link:
        assert link.send_angles([90, 75, 110, 90, 90, 90]) is False
        assert link.send_resume() is True
        # Przycinanie per kanał (bark min 15, łokieć max 135, chwytak max 171)
        assert link.send_angles([-5, 0, 180, 190, -10, 180]) is True
        assert mock_port.tx_lines[-1] == "<0,15,135,180,0,171>"

        # <P> zwraca ArmStatus i aktualizuje last_status
        st = link.query_status(timeout_s=0.2)
        assert st is not None
        assert st.angles == (90, 75, 110, 90, 90, 47)
        assert st.fsr == 260
        assert link.last_status == st

        # <S> blokuje wysyłkę kolejnych kątów do czasu <R>
        assert link.send_stop() is True
        assert link.stopped is True
        assert link.send_angles([90, 75, 110, 90, 90, 90]) is False
        assert mock_port.tx_lines[-1] == "<S>"

        assert link.send_resume() is True
        assert link.stopped is False
        assert link.send_home() is True
        assert mock_port.tx_lines[-1] == "<H>"

    # Wyjście z context managera wysyła <H> i zamyka port
    assert mock_port.tx_lines[-1] == "<H>"
    assert mock_port.closed is True


def test_poll_responses_fragmented_chunks_and_errors():
    mock_port = MockArduinoPort(initial_rx=b"READY\r\n")
    link = SerialLink(
        port="COM4",
        ready_timeout=0.5,
        serial_factory=lambda p, b, t: mock_port,
    )
    link.connect()

    # Fragmentowana linia POS + ERR w osobnych kawałkach
    mock_port.push_rx(b"POS 10,20,30,")
    assert link.poll_responses() == []
    mock_port.push_rx(b"40,50,60 F=123\r\nERR range\r\n")
    events = link.poll_responses()

    assert [e.kind for e in events] == ["pos", "error"]
    assert link.last_status is not None and link.last_status.fsr == 123
    assert link.last_error == "ERR range"
    assert link.error_count == 1
    link.close(go_home=False)
    assert "<H>" not in mock_port.tx_lines


def test_disconnect_on_write_error_is_handled_gracefully():
    mock_port = MockArduinoPort(initial_rx=b"READY\r\n")
    link = SerialLink(
        port="COM4",
        ready_timeout=0.5,
        serial_factory=lambda p, b, t: mock_port,
    )
    link.connect()
    assert link.send_resume()
    mock_port.fail_on_write = True

    assert link.send_frame("<90,75,110,90,90,90>") is False
    assert link.connected is False
    assert link.last_error is not None
    link.close(go_home=True)
    assert mock_port.closed is True


def test_replay_streams_frames_into_serial_link(tmp_path: Path):
    cfg = load_config()
    frames = [_make_hand(x_wrist=0.3 + i * 0.1, y_wrist=0.5) for i in range(4)]
    rec_path = tmp_path / "rec.npy"
    save_recorded_landmarks(frames, rec_path)

    mock_port = MockArduinoPort(initial_rx=b"READY\r\n")
    with SerialLink.from_config(
        cfg,
        port="COM9",
        ready_timeout=0.5,
        serial_factory=lambda p, b, t: mock_port,
    ) as link:
        assert link.send_resume()
        results = run_replay(
            rec_path,
            cfg,
            dry_run=False,
            use_filter=True,
            no_gui=True,
            serial_link=link,
        )

    assert len(results) == 4
    # Z aktywnym portem replay --no-gui zachowuje tempo (realtime) i odpytuje <P>;
    # ramki kątów idą w kolejności, a na końcu <H> przy zamknięciu context managera
    angle_lines = [line for line in mock_port.tx_lines if "," in line]
    assert angle_lines == [r.packet for r in results]
    assert mock_port.tx_lines[-1] == "<H>"


@pytest.mark.parametrize("disconnect", [True, False])
def test_stop_survives_reconnect_and_close(disconnect):
    first, second = MockArduinoPort(), MockArduinoPort()
    ports = iter([first, second])
    link = SerialLink(port="COM9", serial_factory=lambda *_: next(ports))
    link.connect()
    first.fail_on_write = disconnect
    assert link.send_stop() is not disconnect
    assert link.stopped
    link.close()
    link.connect()
    assert link.stopped and not link.send_home()
    assert not link.send_frame("<90,75,110,90,90,90>")
    link.close()
    assert second.tx_lines == ["<S>"]


def test_diagnostics_does_not_send_home():
    from tools.diagnostics import read_fsr

    port = MockArduinoPort()
    link = SerialLink(port="COM1", serial_factory=lambda *_: port)
    read_fsr(link, 1)
    assert port.tx_lines == ["<S>", "<P>"]
    assert port.closed


@pytest.mark.parametrize("already_stopped", [False, True])
def test_reset_without_disconnect(already_stopped):
    port = MockArduinoPort()
    link = SerialLink(port="COM9", serial_factory=lambda *_: port)
    link.connect()
    if already_stopped:
        link.send_stop()
    port.push_rx(b"READY\n")
    link.poll_responses()
    assert link.stopped and link.interlock and link.ready
    assert port.tx_lines == ["<S>"] * (2 + already_stopped)
    assert not link.send_home()
    assert link.send_resume() and not link.interlock


def test_reconnect_in_steps(monkeypatch):
    first, second = MockArduinoPort(), MockArduinoPort(b"")
    ports = iter([first, second])
    link = SerialLink(port="COM9", serial_factory=lambda *_: next(ports))
    link.connect()
    first.fail_on_write = True
    assert not link.request_status() and not link.ready
    monkeypatch.setattr("host.serial_link.link.time.sleep", lambda _: pytest.fail("blokujące oczekiwanie"))
    assert not link.try_reconnect()
    assert not link.send_resume() and not link.send_home()
    second.push_rx(b"REA")
    assert not link.try_reconnect()
    second.push_rx(b"DY\n")
    assert link.try_reconnect() and link.stopped and link.interlock
    assert second.tx_lines == ["<S>"]
    assert link.send_resume() and link.send_home()


def test_pwm_fault_is_latched():
    port = MockArduinoPort()
    link = SerialLink(port="COM9", serial_factory=lambda *_: port)
    link.connect()
    port.push_rx(b"ERR PWM\n")
    link.poll_responses()
    assert link.pwm_fault and not link.ready and link.stopped
    assert not link.try_reconnect() and not link.send_resume()
    link.close()
    assert port.tx_lines == ["<S>"]

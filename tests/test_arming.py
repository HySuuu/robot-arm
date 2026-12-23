"""Etapy 263, 266 i 268: host połączony ze skompilowanym firmware."""

import re

import pytest

from host.main import build_parser, main
from host.runtime.replay import run_replay
from host.serial_link import SerialLink
from host.serial_link.protocol import numbered, parse_response
from tests.firmware_port import FirmwarePort, build
from tests.test_serial_link import MockArduinoPort

GOAL = [150, 75, 110, 90, 90, 90]
REST = [90, 75, 110, 90, 90, 90]


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    return build(tmp_path_factory.mktemp("bridge"))


@pytest.fixture
def uno(exe):
    port = FirmwarePort(exe)
    yield port
    port.stop()


def connect(uno, **kwargs):
    link = SerialLink(port="COM9", serial_factory=lambda *_: uno, numbered_commands=True, **kwargs)
    link.connect()
    return link


def moving(uno, ms=300):
    before = len(uno.track)
    uno.wait(ms)
    return uno.track[-1] != uno.track[before]


def test_connection_requires_arming(uno):
    link = connect(uno)
    assert link.stopped and link.interlock and link.session
    assert uno.tx == ["<S>", f"<N{link.session:04X}>"]
    assert link.firmware.version == 2 and link.firmware.supported
    assert not link.send_angles(GOAL) and not link.send_home()
    assert not moving(uno, 2000)
    assert link.send_resume() and link.send_angles(GOAL)
    assert uno.tx[-2:] == [
        numbered("<R>", link.session, 1),
        numbered("<150,75,110,90,90,90>", link.session, 2),
    ]
    assert moving(uno)
    assert link.query_status().angles[0] > 100


def test_reset_during_motion_needs_new_arming(uno):
    link = connect(uno)
    old = link.session
    link.send_resume()
    link.send_angles(GOAL)
    uno.wait(300)
    uno.reset()
    link.poll_responses()
    assert link.stopped and link.interlock and not link.send_angles(GOAL)
    uno.inject(numbered("<150,75,110,90,90,90>", old, 3))
    assert not moving(uno, 1000)
    link.poll_responses()
    assert link.session != old
    assert link.send_resume() and link.send_angles(GOAL) and moving(uno)


@pytest.mark.parametrize("reset", [True, False])
def test_disconnect_and_reconnect(uno, reset):
    """Port wraca z resetem Uno albo bez niego. Ruch nie rusza sam w żadnym przypadku."""
    link = connect(uno)
    old = link.session
    link.send_resume()
    link.send_angles(GOAL)
    uno.wait(300)
    uno.unplugged = True
    assert not link.send_angles(GOAL)
    assert not link.connected and link.stopped and link.interlock
    uno.wait(3000)
    assert uno.track[-1] == uno.track[-230] and uno.track[-1][0] > 110  # stoi w miejscu
    uno.unplugged = False
    link._last_reconnect_try = float("-inf")
    # Otwarcie portu może zresetować Uno i odciąć impulsy, więc czeka na operatora.
    assert not link.try_reconnect() and link._pending_until is None and link.awaiting_operator
    assert not link.send_resume() and not link.awaiting_operator
    if reset:
        uno.reset()
        assert link.try_reconnect()
        link.poll_responses()
        assert link.session not in (None, old)
    else:
        assert not link.try_reconnect()  # bez READY host nie uznaje połączenia
    assert not link.send_angles(GOAL)
    for frame in (numbered("<R>", old, 3), numbered("<150,75,110,90,90,90>", old, 9)):
        uno.inject(frame) if reset else None
    assert not moving(uno, 2000)
    assert link.send_resume() is reset
    assert link.send_angles(GOAL) is reset
    assert moving(uno) is reset


def test_silence_without_reset_blocks_host(uno):
    """Host zawiesza się na 0,6 s. Kolejny cel nie wznawia ruchu, dopiero send_resume()."""
    link = connect(uno)
    link.send_resume()
    link.send_angles(GOAL)
    uno.wait(600)
    assert link.send_angles(GOAL)
    link.poll_responses()
    assert link.interlock and link.stopped
    assert "<S>" in uno.tx[-3:] and uno.tx[-1].startswith("<N")
    assert not moving(uno, 1000)
    link.poll_responses()
    assert link.send_resume() and link.send_angles(GOAL) and moving(uno)


def test_status_polling_keeps_link_without_hand(uno):
    link = connect(uno)
    link.send_resume()
    link.send_angles(GOAL)
    for _ in range(8):
        uno.wait(250)
        assert link.query_status()
    assert uno.track[-1] == pytest.approx(REST, abs=0.1)
    assert link.send_angles(GOAL)
    link.poll_responses()
    assert not link.interlock and moving(uno)


def test_controller_fault_blocks_host(uno):
    link = connect(uno)
    link.send_resume()
    uno.fault()
    uno.rx = b""  # komunikat o awarii przepadł
    assert link.send_angles(GOAL)
    link.poll_responses()
    assert link.pwm_fault and not link.connected
    assert not link.try_reconnect() and not link.send_resume()
    assert not moving(uno, 1000)


def test_old_firmware_gets_plain_frames():
    port = MockArduinoPort()
    link = SerialLink(port="COM9", serial_factory=lambda *_: port, numbered_commands=True)
    link.connect()
    assert link.session is None and link.error_count == 0 and link.last_error is None
    assert port.tx_lines[0] == "<S>"  # stary firmware po READY przyjmuje ruch od razu
    assert link.stopped and link.send_resume() and link.send_angles(GOAL)
    assert port.tx_lines[1:] == ["<R>", "<150,75,110,90,90,90>"]


def test_resume_waits_for_session():
    port = MockArduinoPort(b"")
    link = SerialLink(port="COM9", serial_factory=lambda *_: port, numbered_commands=True)
    link.connect(wait_for_ready=False)
    port.push_rx(b"PROTO 2 003F\nREADY\n")
    link.poll_responses()
    assert link.negotiating and not link.send_resume()
    offered = port.tx_lines[-1][2:6]
    port.push_rx(b"SESSION 0000\n")
    link.poll_responses()
    assert link.session is None
    port.push_rx(f"SESSION {offered}\n".encode())
    link.poll_responses()
    assert link.session == int(offered, 16) and link.send_resume()


def test_sequence_wraps():
    assert numbered("<H>", 0x5A3C, 0x10001) == numbered("<H>", 0x5A3C, 1)
    assert numbered("<H>", 0x5A3C, 1).startswith("<@5A3C0001:H*")
    for bad in (0, 0x10000):
        with pytest.raises(ValueError):
            numbered("<H>", bad, 1)
    assert parse_response("SESSION 5A3C").message == "5A3C"
    assert parse_response("SESSION 5a3c").kind == "other"


@pytest.mark.parametrize(
    "args,message",
    [
        ([], "wymaga --arm"),
        (["--arm", "--dry-run"], "--arm dotyczy"),
    ],
)
def test_headless_motion_needs_flag(monkeypatch, capsys, args, message):
    monkeypatch.setattr("host.main.SerialLink.from_config", lambda *a, **k: pytest.fail("USB"))
    with pytest.raises(SystemExit):
        main(["--replay", "tests/data/przyklad_dlon.npy", "--no-gui", *args])
    assert message in re.sub(r"\s+", " ", capsys.readouterr().err)
    assert not build_parser().parse_args([]).arm


def test_headless_replay_without_arming_sends_nothing(uno):
    from host.config import load_config

    link = connect(uno)
    with pytest.raises(RuntimeError, match="STOP"):
        run_replay("tests/data/przyklad_dlon.npy", load_config(), no_gui=True, serial_link=link)
    assert not any("," in frame for frame in uno.tx)


def test_command_line_arms_once(uno, monkeypatch):
    original = SerialLink.from_config
    monkeypatch.setattr(
        "host.main.SerialLink.from_config",
        lambda cfg, **kw: original(cfg, **kw, serial_factory=lambda *_: uno),
    )
    main(["--replay", "tests/data/przyklad_dlon.npy", "--no-gui", "--arm", "--port", "COM9"])
    commands = [frame.strip("<>").split(":")[-1].split("*")[0] for frame in uno.tx]
    assert commands.count("R") == 1 and commands[0] == "S" and [c for c in commands if c != "P"][-1] == "H"
    assert sum("," in c for c in commands) > 50
    assert not any(b in uno.rx for b in (b"ERR arm", b"ERR session", b"ERR stale"))

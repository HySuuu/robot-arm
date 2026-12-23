"""Zachowanie po resecie i utracie łączności wybrane przez użytkownika 23.12.2026."""

import pytest

from host.serial_link import SerialLink
from host.serial_link.protocol import Feature
from tests.firmware_port import FirmwarePort, build

GOAL = [150, 75, 110, 90, 90, 90]
REST = [90, 75, 110, 90, 90, 90]


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    return build(tmp_path_factory.mktemp("power"))


@pytest.fixture
def boot(exe):
    """Firmware z rzeczywistym odstępem włączania serw."""
    port = FirmwarePort(exe, startup_ms=400)
    yield port
    port.stop()


@pytest.fixture
def uno(exe):
    port = FirmwarePort(exe)
    yield port
    port.stop()


def drive(uno, ms, frame="<150,75,110,90,90,90>"):
    for _ in range(ms // 100):
        uno.inject(frame)
        uno.wait(100)


def test_no_pulses_until_armed(boot):
    boot.wait(5000)
    for frame in ("<150,75,110,90,90,90>", "<H>", "<S>", "<P>", "<A>", "<S>"):
        boot.inject(frame)
        boot.wait(100)
    assert not any(boot.powered())


def test_channels_start_one_by_one_then_move(boot):
    boot.inject("<R>")
    counts = []
    for _ in range(24):
        drive(boot, 100)
        counts.append(sum(boot.powered()))
    assert counts == [min(6, 1 + i // 4) for i in range(24)]
    assert boot.track[-1] == REST  # ruch dopiero po ostatnim kanale
    drive(boot, 300)
    assert boot.track[-1][0] > 100
    boot.reset()
    assert not any(boot.powered())


@pytest.mark.parametrize("silence", [True, False])
def test_stop_or_silence_interrupts_startup(boot, silence):
    boot.inject("<R>")
    drive(boot, 900)
    before = boot.powered()
    assert before == [True] * 3 + [False] * 3
    if not silence:
        boot.inject("<S>")
    boot.wait(3000)
    after = boot.powered()
    assert sum(after) == 3 + silence  # po ciszy przerywa dopiero watchdog
    boot.inject("<R>")
    drive(boot, 2400)
    assert all(boot.powered())


def test_service_step_powers_only_its_axis(boot):
    boot.inject("<A><J2+>")
    boot.wait(100)
    assert boot.powered() == [False, False, True, False, False, False]
    assert boot.track[-1] == [90, 75, 111, 90, 90, 90]


@pytest.mark.parametrize("last_poll", [0, 100, 249, 400, 499])
def test_silence_never_starts_return(uno, last_poll):
    """Ostatnie <P> tuż przed utratą USB nie wystarcza do rozpoczęcia powrotu."""
    uno.inject("<R>")
    drive(uno, 300)
    uno.wait(last_poll // 10 * 10)
    uno.inject("<P>")
    uno.wait(3000)
    base = [row[0] for row in uno.track]
    assert all(b >= a for a, b in zip(base, base[1:])) and base[-1] == base[-240]
    uno.rx = b""
    uno.inject("<H>")
    assert uno.rx == b"ERR arm\r\n"


def test_loss_during_return_stops_midway(uno):
    uno.inject("<R>")
    drive(uno, 1000, "<180,75,110,90,90,90>")
    for _ in range(2):
        uno.wait(250)
        uno.inject("<P>")
    uno.wait(3000)
    assert 100 < uno.track[-1][0] < 150 and uno.track[-1] == uno.track[-200]


def test_closing_program_waits_for_home(uno, monkeypatch):
    link = SerialLink(port="COM9", serial_factory=lambda *_: uno, numbered_commands=True)
    link.connect()
    assert Feature.HOLD_ON_LOSS | Feature.PULSES_ON_ARM in link.firmware.features
    link.send_resume()
    for _ in range(5):
        link.send_angles(GOAL)
        uno.wait(100)
    monkeypatch.setattr("host.serial_link.link.time.sleep", lambda s: uno.wait(round(s * 100) * 10))
    link.close()
    uno.wait(3000)
    assert uno.track[-1] == REST

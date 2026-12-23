"""Etapy 269–276: wersja, funkcje, numery żądań, uszkodzone ramki, dziennik i zgodność."""

import json

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
import pytest

from host.config import load_config
from host.serial_link import SerialLink
from host.serial_link.journal import Journal
from host.serial_link.protocol import Feature, Firmware, format_frame, numbered, parse_response
from tests.firmware_port import FirmwarePort, build
from tests.test_serial_link import MockArduinoPort

CFG = load_config()
REST = [90, 75, 110, 90, 90, 90]
GOAL = [150, 75, 110, 90, 90, 90]
SESSION = 0x5A3C
RUN = settings(
    max_examples=150,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    return build(tmp_path_factory.mktemp("bridge"))


@pytest.fixture
def uno(exe):
    port = FirmwarePort(exe)
    yield port
    port.stop()


def link_to(port, **kwargs):
    link = SerialLink(port="COM9", serial_factory=lambda *_: port, numbered_commands=True, **kwargs)
    link.connect()
    return link


def armed(uno):
    uno.reset()
    uno.inject(f"<N{SESSION:04X}>")
    uno.inject(numbered("<R>", SESSION, 1))
    uno.rx = b""


# 269, 270


def test_version_and_features(uno):
    link = link_to(uno)
    assert link.firmware == Firmware(2, Feature(0x1BF))
    assert Feature.JOG in link.firmware.features and Feature.MEASURED not in link.firmware.features
    uno.reset()
    assert uno.rx == b"PROTO 2 01BF\r\nREADY\r\n"  # stary host rozpoznaje osobny wiersz READY


@pytest.mark.parametrize("line", ["PROTO", "PROTO 2", "PROTO x 003F", "PROTO 2 3F", "PROTO 2 003f"])
def test_malformed_version_is_ignored(line):
    assert parse_response(line).kind == "other"


def test_unknown_feature_bits_are_kept():
    fw = parse_response("PROTO 2 803F").firmware
    assert fw.supported and int(fw.features) == 0x803F


# 271


def test_commanded_is_not_measured(uno):
    link = link_to(uno)
    link.send_resume()
    link.send_angles(GOAL)
    uno.wait(100)
    status = link.query_status()
    assert status.commanded == status.angles == (102, 75, 110, 90, 90, 90)
    assert status.measured is None


# 272, 273


def test_sessions_are_unique(uno):
    seen, connections = set(), set()
    link = link_to(uno)
    for _ in range(20):
        seen.add(link.session)
        connections.add(link.connection_id)
        link.close()
        uno.reset()
        link.connect()
    assert len(connections) == 20 and len(seen) >= 19


def test_answers_match_requests(uno):
    link = link_to(uno)
    link.send_resume()
    link.send_angles(GOAL)
    link.request_status()
    events = link.poll_responses()
    assert [(e.kind, e.request) for e in events] == [("ack", 1), ("ack", 2), ("pos", 3)]
    assert not link._pending and link.unanswered == 0 and link.latency_s < 1
    # Spóźniony POS innego żądania nie jest odpowiedzią na bieżące.
    uno.rx = b"POS 1,15,1,1,1,9 F=0 #7000\r\n"
    assert link.query_status().commanded[0] == 90


def test_stop_is_confirmed(uno):
    link = link_to(uno)
    link.send_resume()
    link.send_stop()
    assert not link.stop_confirmed
    link.poll_responses()
    assert link.stop_confirmed
    assert uno.tx[-2:] == ["<S>", numbered("<S>", link.session, 2)]


def test_unconfirmed_stop_is_repeated(uno, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("host.serial_link.link.time.monotonic", lambda: clock[0])
    link = link_to(uno)
    link.send_resume()
    link.poll_responses()
    write, uno.write = uno.write, lambda data: len(data)  # ramki giną po drodze
    link.send_stop()
    uno.write = write
    count = len(uno.tx)
    link.poll_responses()
    assert len(uno.tx) == count
    clock[0] += 0.6
    link.poll_responses()
    assert uno.tx[-2] == "<S>" and link.unanswered == 1
    link.poll_responses()
    assert link.stop_confirmed


def test_host_notices_stopped_controller(uno):
    link = link_to(uno)
    link.send_resume()
    uno.inject("<S>")
    assert link.send_angles(GOAL)
    link.poll_responses()
    assert link.interlock and link.stopped


# 274


def test_protocol_lines_survive_any_chunking():
    text = b"PROTO 2 003F\r\nREADY\r\nPOS 1,2,3,4,5,6 F=7 #00FF\r\nERR stale #0002\r\nACK #0003\r\n"

    @RUN
    @given(st.lists(st.integers(1, len(text) - 1), max_size=12))
    def check(cuts):
        port = MockArduinoPort(b"")
        link = SerialLink(port="COM9", serial_factory=lambda *_: port)
        link.connect(wait_for_ready=False)
        events = []
        edges = [0, *sorted(set(cuts)), len(text)]
        for a, b in zip(edges, edges[1:]):
            port.push_rx(text[a:b])
            events += link.poll_responses()
        assert [(e.kind, e.request) for e in events] == [
            ("proto", None),
            ("ready", None),
            ("pos", 255),
            ("error", 2),
            ("ack", 3),
        ]

    check()


@RUN
@given(st.binary(max_size=1500))
def test_host_parser_accepts_any_bytes(data):
    port = MockArduinoPort()
    link = SerialLink(port="COM9", serial_factory=lambda *_: port)
    link.connect()
    port.push_rx(data)
    link.poll_responses()
    assert link.stopped and len(link._rx_buf) <= 1024


def test_random_bytes_never_move_unarmed_controller(uno):
    alphabet = st.sampled_from(b"<>@:*,0123456789ABCDEFSHPVNQJ+-\r\n \x00\xff")

    @RUN
    @given(st.lists(alphabet, max_size=160).map(bytes))
    def check(data):
        # W alfabecie nie ma R, więc nic nie uzbraja sterownika do zwykłego ruchu.
        uno.reset()
        uno.raw(data)
        before = uno.targets()
        uno.raw(b"\n<S>")
        uno.wait(100)
        assert uno.targets() == uno.track[-1]
        # Bez pełnej sekwencji <A><J..> cele się nie zmieniają.
        if b"J" not in data:
            assert before == REST
        assert all(j.min_deg <= v <= j.max_deg for j, v in zip(CFG.joints, before))

    check()


def test_mixed_stream_keeps_last_valid_goal(uno):
    """Powtórzone, ucięte, obce i uszkodzone ramki między poprawnymi nie zmieniają wyniku."""
    angles = st.tuples(*(st.integers(int(j.min_deg), int(j.max_deg)) for j in CFG.joints[:5]))
    fault = st.sampled_from(["ok", "powtorz", "utnij", "obca", "zamien", "stary"])

    @RUN
    @given(st.lists(st.tuples(angles, fault, st.integers(0, 10**6)), min_size=1, max_size=12))
    def check(steps):
        armed(uno)
        expected, last = REST, None
        for number, (goal, kind, seed) in enumerate(steps, 2):
            frame = numbered(format_frame([*goal, 90]), SESSION, number)
            uno.rx = b""
            if kind in ("ok", "powtorz"):
                uno.raw(frame.encode() + b"\n")
                assert uno.rx == f"ACK #{number:04X}\r\n".encode()
                expected, last = [*goal, 90], frame
                if kind == "powtorz":
                    uno.raw(frame.encode() + b"\n")
                    assert uno.rx.endswith(f"ERR stale #{number:04X}\r\n".encode())
            elif kind == "utnij":
                uno.raw(frame[: 1 + seed % (len(frame) - 1)].encode() + b"\n")
                assert uno.rx.startswith(b"ERR")
            elif kind == "obca":
                uno.raw(numbered(format_frame([*goal, 90]), SESSION + 1, number).encode())
                assert uno.rx.startswith(b"ERR session")
            elif kind == "zamien":
                place = 1 + seed % (len(frame) - 2)
                data = bytearray(frame.encode())
                data[place] ^= 1 << (seed % 7)
                uno.raw(bytes(data) + b"\n")
            elif last:
                uno.raw(last.encode())
                assert uno.rx.startswith(b"ERR stale")
            assert uno.targets() == expected

    check()


# 275


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_journal_shows_reset_and_timeout(uno, tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("host.serial_link.link.time.monotonic", lambda: clock[0])
    path = tmp_path / "usb.jsonl"
    link = link_to(uno, journal=Journal(path))
    link.send_resume()
    link.poll_responses()
    uno.reset()
    link.poll_responses()
    link.poll_responses()
    write, uno.write = uno.write, lambda data: len(data)
    link.request_status()
    uno.write = write
    clock[0] += 0.6
    link.poll_responses()
    uno.unplugged = True
    link.request_status()
    link.close()
    link.journal.close()
    log = rows(path)
    kinds = [r["zdarzenie"] for r in log]
    for kind in ("otwarcie", "gotowy", "reset", "timeout", "utrata", "zamkniecie", "tx", "rx"):
        assert kind in kinds
    assert next(r for r in log if r["zdarzenie"] == "timeout")["polecenie"] == "<P>"
    assert {r["polaczenie"] for r in log} == {link.connection_id}
    assert [r["t"] for r in log] == sorted(r["t"] for r in log)


def test_journal_rotates_and_survives_errors(tmp_path):
    path = tmp_path / "usb.jsonl"
    journal = Journal(path, limit=500)
    for i in range(40):
        journal.write("tx", ramka=f"ą{i}")
    assert rows(path)[-1]["ramka"] == "ą39"
    assert rows(path.with_name("usb.jsonl.1"))
    journal._stream.close()  # np. odłączony dysk
    journal.write("tx")
    journal.write("tx")
    journal.close()


# 276


def test_missing_ready_line_version_means_protocol_1():
    port = MockArduinoPort()
    link = link_to(port)
    assert link.firmware == Firmware() and link.session is None
    assert link.send_resume() and link.send_angles(GOAL) and link.query_status()
    assert link.unanswered == 0
    assert port.tx_lines == ["<S>", "<R>", "<150,75,110,90,90,90>", "<P>"]


def test_newer_protocol_allows_only_stop_and_reading():
    port = MockArduinoPort(b"PROTO 3 003F\r\nREADY\r\n")
    link = link_to(port)
    assert not link.firmware.supported
    assert not link.send_resume() and "Zaktualizuj" in link.last_error
    assert not link.send_angles(GOAL) and not link.send_home()
    assert link.query_status() and link.send_stop()
    assert set(port.tx_lines) == {"<S>", "<P>"}


def test_missing_features_limit_host():
    port = MockArduinoPort(b"PROTO 2 0001\r\nREADY\r\n")  # bez sesji, ACK i ramek Q
    link = link_to(port, precise=True)
    assert link.send_resume() and link.send_angles(GOAL)
    assert port.tx_lines[-1] == "<150,75,110,90,90,90>"
    assert not link.send_frame("<Q15000,7500,11000,9000,9000,9000>")


def test_lost_session_answer_blocks_motion(monkeypatch):
    port = MockArduinoPort(b"PROTO 2 003F\r\nREADY\r\n")
    monkeypatch.setattr("host.serial_link.link.REPLY_S", 0.05)
    link = link_to(port)
    assert link.session is None and link.last_error == "Brak potwierdzenia sesji"
    assert not link.send_resume() and not link.send_angles(GOAL)
    offered = port.tx_lines[-1][2:6]
    port.push_rx(f"SESSION {offered}\n".encode())
    link.poll_responses()
    assert link.send_resume()


def test_version_does_not_survive_reset_to_old_firmware(uno):
    link = link_to(uno)
    uno.rx = b"READY\r\n"
    link.poll_responses()
    assert link.firmware == Firmware() and link.session is None and link.stopped


def test_document_examples_match_code(uno):
    import re

    from tests.firmware_port import FIRMWARE

    text = (FIRMWARE.parents[1] / "docs/49_protokol.md").read_text(encoding="utf-8")
    bits = dict(re.findall(r"^\| ([0-9A-F]{4}) \| (\w+) \|", text, re.M))
    assert bits == {f"{f.value:04X}": f.name for f in Feature}
    for frame in re.findall(r"program  (<\S+>)", text):
        uno.inject(frame)
    assert uno.rx.split(b"\r\n")[-4:] == [b"SESSION 5A3C", b"ACK #0001", b"ACK #0002", b""]

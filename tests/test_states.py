"""Tabela przejść z docs/47_stany.md wykonana na skompilowanym firmware."""

from pathlib import Path
import re

import pytest

from host.serial_link.protocol import numbered
from tests.firmware_port import FirmwarePort, build

TEXT = (Path(__file__).resolve().parents[1] / "docs/47_stany.md").read_text(encoding="utf-8")
ROWS = re.findall(r"^\| ([^|]+) \| `(<[^`]+>)` \| ([^|]+) \| ([^|]+) \|$", TEXT, re.M)
SETUP = {
    "Oczekiwanie": [],
    "Gotowość": ["<R>"],
    "STOP": ["<R>", "<S>"],
    "Zgoda": ["<R>", "<S>", "<A>"],
    "Krok": ["<R>", "<S>", "<A>", "<J0+>"],
}


@pytest.fixture(scope="module")
def uno(tmp_path_factory):
    port = FirmwarePort(build(tmp_path_factory.mktemp("stany")))
    yield port
    port.stop()


def ask(uno, frame):
    uno.rx = b""
    uno.inject(frame)
    return uno.rx.decode().strip()


def state(uno):
    mode = ask(uno, "<V>")
    if mode != "JOG STOP":
        return {"JOG RUN": "Gotowość", "JOG ARMED": "Zgoda", "JOG BUSY": "Krok"}[mode]
    reply = ask(uno, "<90,75,110,90,90,90>")
    if reply == "ERR session":
        reply = ask(uno, numbered("<90,75,110,90,90,90>", 0x5A3C, 1)).split(" #")[0]
    return "Oczekiwanie" if reply == "ERR arm" else "STOP"


def test_table_covers_states():
    assert len(ROWS) == 20 and {r[0] for r in ROWS} == set(SETUP)


@pytest.mark.parametrize("before,frame,reply,after", ROWS)
def test_transition(uno, before, frame, reply, after):
    uno.reset()
    for setup in SETUP[before]:
        uno.inject(setup)
    assert state(uno) == before
    answer = ask(uno, frame)
    assert (f"`{answer}`" if answer else "brak") == reply
    assert state(uno) == after


def test_jog_from_waiting_does_not_arm(uno):
    uno.reset()
    uno.inject("<A>")
    assert ask(uno, "<J0+>") == "JOG BUSY"
    uno.wait(100)
    assert state(uno) == "Oczekiwanie"

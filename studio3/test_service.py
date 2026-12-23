from pathlib import Path
import shutil
import subprocess

import pytest

from host.config import load_config

from .service import Session


class Wire:
    def __init__(self):
        self.data = b""
        self.tx = []
        self.closed = False

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, n):
        data, self.data = self.data[:n], self.data[n:]
        return data

    def write(self, data):
        self.tx.append(data.decode().strip())
        return len(data)

    def close(self):
        self.closed = True


@pytest.fixture
def bench():
    port = Wire()
    s = Session(load_config(), lambda _: None, lambda: port.now)
    port.now = 0
    s.open("COM7", lambda *a, **kw: port)
    return s, port


def boot(s, p):
    p.data = b"REA"
    s.tick()
    assert not p.tx
    p.data = b"DY\r\n"
    s.tick()
    assert p.tx == ["<S>", "<V>"]
    p.data = b"JOG STOP\n"
    s.tick()
    assert not s.available and p.tx[-1] == "<P>"
    p.data = b"POS 90,75,110,90,90,90 F=13\n"
    s.tick()
    assert s.available


@pytest.mark.parametrize(
    "line", [b"READY\n", b"ERR PWM\n", b"ERR cmd\n", b"POS 90,75,110,90,90,90 F=1024\n", b"x" * 97]
)
def test_fault(bench, line):
    s, p = bench
    boot(s, p)
    p.data = line
    s.tick()
    assert not s.available and p.closed and s.error
    assert p.tx[-1] == "<S>" and "<H>" not in p.tx


def test_stop_preempts_jog(bench):
    s, p = bench
    boot(s, p)
    s.jog(1, 1)
    s.stop()
    p.data = b"JOG ARMED\nJOG STOP\n"
    s.tick()
    assert not s.available and "<J1+>" not in p.tx


def test_timeout(bench):
    s, p = bench
    boot(s, p)
    p.now = 0.31
    with pytest.raises(ValueError):
        s.jog(0, 1)
    p.now = 0.46
    s.tick()
    assert p.closed and not s.available
    s.tick()
    assert p.tx[-1] == "<S>"


def test_short_write(bench, monkeypatch):
    s, p = bench
    monkeypatch.setattr(p, "write", lambda _: 0)
    p.data = b"READY\n"
    s.tick()
    assert s.error and p.closed


def test_firmware_roundtrip(bench, tmp_path):
    compiler = shutil.which("g++")
    if not compiler:
        pytest.skip("g++")
    root = Path(__file__).resolve().parents[1]
    src = tmp_path / "bridge.cpp"
    src.write_text(r"""
#include <iostream>
#include <string>
#include "arm_logic.h"
int main(){
 arm_ctrl::ArmController arm;
 arm.begin(0);
 arm.step(0,0);
 std::string cmd;
 unsigned ms;
 while(std::cin>>ms>>cmd){
   arm.step(ms,0);
   std::string reply;
   for(char c:cmd){
     auto r=arm.feedChar(c,ms);
     if(r.hasMessage) reply=r.text;
   }
   std::cout<<reply<<std::endl;
 }
}
""")
    exe = tmp_path / "bridge.exe"
    subprocess.run(
        [compiler, "-std=c++11", "-I" + str(root / "firmware/arm_controller"), str(src), "-o", str(exe)],
        check=True,
    )
    s, p = bench
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        try:
            p.data = b"READY\n"
            sent = 0

            def pump():
                nonlocal sent
                p.now += 0.02
                s.tick()
                for cmd in p.tx[sent:]:
                    child.stdin.write(f"{round(p.now * 1000)} {cmd}\n")
                    child.stdin.flush()
                    reply = child.stdout.readline()
                    if reply.strip():
                        p.data += reply.encode()
                    sent += 1

            for _ in range(5):
                pump()
            assert s.available
            for axis in range(6):
                s.jog(axis, 1)
                for _ in range(8):
                    pump()
                assert s.available and tuple(s.goal) == s.status.angles
            s.close()
            assert p.closed and p.tx[-1] == "<S>"
        finally:
            child.stdin.close()


def test_firmware_version(bench):
    s, p = bench
    boot(s, p)
    assert s.firmware.version == 1


@pytest.mark.parametrize("line,text", [(b"PROTO 3 003F", "Zaktualizuj"), (b"PROTO 2 000F", "nie obsługuje")])
def test_incompatible_firmware_is_refused(bench, line, text):
    s, p = bench
    p.data = line + b"\nREADY\n"
    s.tick()
    assert p.closed and text in s.error and p.tx == ["<S>"]


def test_features_are_recognised(bench):
    s, p = bench
    p.data = b"PROTO 2 003F\nREADY\n"
    s.tick()
    assert s.firmware.version == 2 and s.state == "STOP?" and not s.error

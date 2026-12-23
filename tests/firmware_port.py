"""Port szeregowy połączony ze skompilowaną logiką arm_logic.h i sterowanym zegarem."""

from pathlib import Path
import shutil
import subprocess

import pytest

FIRMWARE = Path(__file__).resolve().parents[1] / "firmware/arm_controller"
BRIDGE = r"""
#include <iomanip>
#include <iostream>
#include <string>
#include "arm_logic.h"
int main(int argc, char** argv) {
  arm_ctrl::ControllerConfig cfg = arm_ctrl::defaultConfig();
  if (argc > 1) cfg.startupDelayMs = static_cast<uint16_t>(std::stoi(argv[1]));
  arm_ctrl::ArmController arm(cfg);
  unsigned long now = 0;
  std::string word;
  std::cout << std::setprecision(9);
  while (std::cin >> word) {
    if (word == "reset") {
      arm = arm_ctrl::ArmController(cfg);
      arm.begin(now);
      std::cout << arm.identity().text << "\nREADY\n";
    } else if (word == "quiet") {
      // Bajty zapisane szesnastkowo, także niedrukowalne.
      std::string hex;
      std::cin >> hex;
      for (size_t i = 0; i + 1 < hex.size(); i += 2) {
        const arm_ctrl::Response r =
            arm.feedChar(static_cast<char>(std::stoi(hex.substr(i, 2), nullptr, 16)), now);
        if (r.hasMessage) std::cout << r.text << '\n';
      }
    } else if (word == "targets") {
      std::cout << "=";
      for (int i = 0; i < 6; ++i) std::cout << ' ' << arm.targetDeg(i);
      std::cout << '\n';
    } else if (word == "powered") {
      std::cout << "=";
      for (int i = 0; i < 6; ++i) std::cout << ' ' << arm.isPowered(i);
      std::cout << '\n';
    } else if (word == "fault") {
      arm.fault();
      std::cout << "ERR PWM\n";
    } else if (word == "wait") {
      unsigned long ms;
      std::cin >> ms;
      for (; ms >= 10; ms -= 10) {
        arm.step(now += 10, 0);
        std::cout << "=";
        for (int i = 0; i < 6; ++i) std::cout << ' ' << arm.currentDeg(i);
        std::cout << '\n';
      }
    } else {
      for (char c : word) {
        const arm_ctrl::Response r = arm.feedChar(c, now);
        if (r.hasMessage) std::cout << r.text << '\n';
      }
    }
    std::cout << "." << std::endl;
  }
}
"""


def build(folder):
    compiler = shutil.which("g++")
    if compiler is None:
        pytest.skip("Brak kompilatora g++ w PATH")
    source, exe = folder / "bridge.cpp", folder / "bridge.exe"
    source.write_text(BRIDGE, encoding="utf-8")
    subprocess.run(
        [compiler, "-std=c++11", "-Wall", "-Werror", f"-I{FIRMWARE}", str(source), "-o", str(exe)], check=True
    )
    return exe


class FirmwarePort:
    """Uno z zasilaniem niezależnym od portu: zamknięcie portu nie zeruje stanu."""

    def __init__(self, exe, startup_ms=0):
        # Zero skraca próby ruchu. Kolejność włączania serw sprawdza test_power.py.
        self.child = subprocess.Popen(
            [exe, str(startup_ms)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        self.rx = b""
        self.tx = []
        self.track = []  # kąty co 10 ms
        self.unplugged = False
        self.reset()

    def _run(self, text):
        self.child.stdin.write(text + "\n")
        self.child.stdin.flush()
        while (line := self.child.stdout.readline().strip()) != ".":
            if not line:
                raise RuntimeError("Koniec procesu firmware")
            if line.startswith("="):
                self.track.append([float(v) for v in line[1:].split()])
            elif not self.unplugged:
                self.rx += line.encode() + b"\r\n"

    def reset(self):
        self._run("reset")

    def fault(self):
        self._run("fault")

    def wait(self, ms):
        self._run(f"wait {ms}")

    def inject(self, frame):
        """Ramka spoza bieżącego połączenia, np. zaległa w buforze systemu."""
        self._run(frame)

    def raw(self, data):
        if data:
            self._run("quiet " + data.hex())

    def targets(self):
        self._run("targets")
        return self.track.pop()

    def powered(self):
        self._run("powered")
        return [bool(v) for v in self.track.pop()]

    def stop(self):
        self.child.stdin.close()
        self.child.wait(5)
        self.child.stdout.close()

    # Interfejs pyserial.
    @property
    def in_waiting(self):
        if self.unplugged:
            raise OSError("Odłączono USB")
        return len(self.rx)

    def read(self, size=1):
        data, self.rx = self.rx[:size], self.rx[size:]
        return data

    def write(self, data):
        if self.unplugged:
            raise OSError("Odłączono USB")
        self.tx.append(data.decode().strip())
        self._run(self.tx[-1])
        return len(data)

    def flush(self):
        pass

    def close(self):
        pass

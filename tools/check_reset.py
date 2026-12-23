"""Etap 262: zachowanie Uno po otwarciu portu i resecie. Program nie uzbraja sterownika."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import time

from host.config import load_config
from host.serial_link.protocol import format_frame, numbered


class Probe:
    def __init__(self, factory, clock=time.monotonic, sleep=time.sleep):
        self.factory, self.clock, self.sleep = factory, clock, sleep
        self.port = None
        self.rx = b""
        self.log = []

    def note(self, text):
        self.log.append([round(self.clock(), 3), text])

    def open(self):
        self.rx = b""
        self.port = self.factory()
        self.note("otwarto port")

    def close(self):
        if self.port is not None:
            self.port.close()
            self.port = None
            self.note("zamknięto port")

    def send(self, frame):
        # Uzbrojenie ani krok serwisowy nie mogą wyjść z tego programu.
        if frame.strip("<>").split(":")[-1][:1] in ("R", "A", "J", "H"):
            raise ValueError("Ramka niedozwolona w tej próbie")
        self.port.write((frame + "\n").encode("ascii"))
        self.note("→ " + frame)

    def lines(self, seconds, until=None):
        """Wiersze odebrane w podanym czasie. Kończy po wierszu zaczynającym się od until."""
        start, found = self.clock(), []
        while self.clock() - start < seconds:
            self.rx += self.port.read(max(1, self.port.in_waiting))
            while b"\n" in self.rx:
                raw, self.rx = self.rx.split(b"\n", 1)
                text = raw.decode("ascii", "replace").strip()
                if text:
                    self.note("← " + text)
                    found.append((self.clock() - start, text))
                    if until and text.startswith(until):
                        return found
            self.sleep(0.005)
        return found

    def ask(self, frame, prefix):
        self.send(frame)
        found = self.lines(1, prefix)
        return found[-1][1] if found and found[-1][1].startswith(prefix) else None

    def ready(self, seconds):
        found = self.lines(seconds, "READY")
        return round(found[-1][0], 3) if found and found[-1][1] == "READY" else None


def run(probe, cfg, timeout=8):
    """Zwraca listę (próba, wynik, zgodne). Brak wyniku oznacza None."""
    rest = format_frame(cfg.rest_angles, cfg.joint_limits)
    results = []

    def add(name, value, passed):
        results.append(dict(proba=name, wynik=value, zgodne=passed))

    def locked(label):
        add(f"{label}: stan po starcie", state := probe.ask("<V>", "JOG"), state == "JOG STOP")
        add(f"{label}: cel bez uzbrojenia", reply := probe.ask(rest, "ERR"), reply == "ERR arm")
        first = probe.ask("<P>", "POS")
        probe.lines(3)
        second = probe.ask("<P>", "POS")
        same = first is not None and second is not None and first.split(" F=")[0] == second.split(" F=")[0]
        add(f"{label}: kąty obliczone po 3 s ciszy", second, same)

    try:
        probe.open()
        first = probe.ready(timeout)
        add("otwarcie portu: czas do READY w s", first, first is not None)
        if first is None:
            return results
        fw = probe.ask("<I>", "PROTO")
        add("wersja i funkcje", fw, fw is not None and fw.startswith("PROTO 2 "))
        locked("otwarcie portu")
        add("sesja", reply := probe.ask("<N5A3C>", "SESSION"), reply == "SESSION 5A3C")

        # Informacja o tym egzemplarzu, oba wyniki są poprawne.
        probe.close()
        probe.sleep(1)
        probe.open()
        add("ponowne otwarcie: czas do READY w s", probe.ready(timeout), None)

        probe.port.dtr = False
        probe.sleep(0.1)
        probe.port.dtr = True
        probe.note("impuls DTR")
        again = probe.ready(timeout)
        add("impuls DTR: czas do READY w s", again, None)
        if again is not None:
            old = probe.ask(numbered(rest, 0x5A3C, 1), "ERR")
            add("ramka sprzed resetu", old, old == "ERR session #0001")
            locked("impuls DTR")
    finally:
        probe.close()
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="Port Uno, np. COM3")
    parser.add_argument("--out", type=Path, required=True, help="Nowy plik JSON z wynikami")
    parser.add_argument(
        "--servos-unpowered",
        action="store_true",
        help="Potwierdzam: zasilanie 5 V serw jest odłączone, a ramię podparte",
    )
    args = parser.parse_args(argv)
    if not args.servos_unpowered:
        parser.error("Odłącz zasilanie serw, podeprzyj ramię i dodaj --servos-unpowered.")
    if args.out.exists():
        parser.error("Plik wyników już istnieje.")
    cfg = load_config()

    def factory():
        from serial import Serial

        return Serial(args.port, cfg.serial.baudrate, timeout=0.05, write_timeout=1)

    probe = Probe(factory)
    results = run(probe, cfg)
    for r in results:
        mark = {True: "OK", False: "NIEZGODNE", None: "zapisano"}[r["zgodne"]]
        print(f"{r['proba']}: {'brak' if r['wynik'] is None else r['wynik']} • {mark}")
    report = dict(
        czas=datetime.now().astimezone().isoformat(), port=args.port, wyniki=results, dziennik=probe.log
    )
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    if any(r["zgodne"] is False for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

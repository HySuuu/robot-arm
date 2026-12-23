"""Single-step commissioning session. Nothing here streams the simulation."""

from time import monotonic

from host.serial_link.protocol import Feature, Firmware, parse_response


class Session:
    def __init__(self, cfg, log, clock=monotonic):
        self.cfg, self.log, self.clock = cfg, log, clock
        self.port = None
        self.rx = bytearray()
        self.state = "Offline"
        self.status = self.goal = self.pending = None
        self.error = ""
        self.locked = False
        self.firmware = self.announced = None

    def open(self, device, factory=None):
        if self.port is not None or not device:
            raise ValueError("Wybierz wolny port.")
        if factory is None:
            from serial import Serial

            factory = Serial
        self.port = factory(device, self.cfg.serial.baudrate, timeout=0, write_timeout=0.1)
        self.rx.clear()
        self.status = self.goal = self.pending = None
        self.state = "READY?"
        self.error = ""
        self.locked = False
        self.firmware = self.announced = None
        self.deadline = self.clock() + 7
        self.log(f"Otwarto {device} • oczekiwanie na READY")

    def send(self, cmd):
        data = (cmd + "\n").encode("ascii")
        if self.port is None or self.port.write(data) != len(data):
            raise OSError("Niepełny zapis USB")
        self.log("→ " + cmd)

    def close(self, error=""):
        self.pending = None
        self.locked = False
        self.status = None
        if self.port is not None:
            try:
                self.send("<S>")
            except (OSError, ValueError):
                error = error or "Nie potwierdzono wysłania STOP"
            try:
                self.port.close()
            except OSError as exc:
                error = error or str(exc)
        self.port = None
        self.error = error
        self.state = "Błąd" if error else "Offline"
        self.log(error or "Rozłączono")

    def stop(self):
        self.pending = None
        self.locked = False
        self.status = None
        if self.port is None:
            return
        self.send("<S>")
        if self.state == "READY?":
            return
        self.state = "STOP?"
        self.deadline = self.clock() + 0.45
        self.send("<V>")

    @property
    def available(self):
        return bool(
            self.port is not None
            and self.state == "STOP"
            and self.locked
            and self.status
            and self.clock() - self.status.timestamp < 0.30
            and self.clock() < self.deadline
        )

    def jog(self, axis, sign):
        if not self.available or axis not in range(6) or sign not in (-1, 1):
            raise ValueError("Brak aktualnego potwierdzenia STOP i POS")
        goal = list(self.status.commanded)
        goal[axis] += sign
        lim = self.cfg.joints[axis]
        if not lim.min_deg <= goal[axis] <= lim.max_deg:
            raise ValueError("Krok przekroczyłby limit osi.")
        self.pending = f"<J{axis}{'+' if sign > 0 else '-'}>"
        self.goal = goal
        self.locked = False
        self.state = "Zgoda"
        self.deadline = self.clock() + 0.30
        self.send("<A>")

    def receive(self, line):
        ev = parse_response(line, timestamp=self.clock())
        if ev is None:
            return
        self.log("← " + ev.raw)
        if ev.kind == "error":
            raise ValueError(ev.raw)
        if ev.kind == "proto":
            self.announced = ev.firmware
            return
        if ev.kind == "ready":
            if self.state != "READY?":
                raise ValueError("Reset Arduino • sprawdź pozycję przed ponownym połączeniem")
            self.firmware = self.announced or Firmware()
            if not self.firmware.supported:
                raise ValueError(f"Zaktualizuj Studio • {self.firmware}")
            if self.firmware.version > 1 and Feature.JOG not in self.firmware.features:
                raise ValueError("Ten firmware nie obsługuje kroków serwisowych")
            self.state = "Start"
            self.stop()
            return
        if self.state == "READY?":
            return
        if self.state == "STOP?" and ev.raw in ("JOG ARMED", "JOG BUSY"):
            return
        if ev.raw == "JOG ARMED" and self.state == "Zgoda" and self.pending:
            cmd, self.pending = self.pending, None
            self.state = "Krok"
            self.send(cmd)
        elif ev.raw == "JOG BUSY" and self.state in ("Krok", "Ruch"):
            self.state = "Ruch"
            self.next_poll = self.clock() + 0.05
        elif ev.raw == "JOG STOP" and self.state in ("STOP?", "Ruch"):
            self.state = "Odczyt"
            self.send("<P>")
        elif ev.kind == "pos":
            if self.state not in ("Odczyt", "STOP"):
                return
            pos = ev.status
            if (
                pos.fsr is None
                or pos.fsr > 1023
                or any(not j.min_deg <= v <= j.max_deg for j, v in zip(self.cfg.joints, pos.angles))
            ):
                raise ValueError("POS poza zakresem konfiguracji")
            self.status = pos
            self.state = "STOP"
            self.locked = True
            self.deadline = self.clock() + 0.45
            self.next_poll = self.clock() + 0.15
        else:
            raise ValueError("Nieoczekiwana odpowiedź • sprawdź firmware 3.5")

    def tick(self):
        if self.port is None:
            return
        try:
            if self.clock() >= self.deadline:
                raise TimeoutError(f"Brak odpowiedzi ({self.state}) • połączenie zamknięte")
            chunk = self.port.read(min(1024, self.port.in_waiting))
            self.rx.extend(chunk)
            while b"\n" in self.rx:
                line, _, self.rx = self.rx.partition(b"\n")
                if len(line) > 96:
                    raise ValueError("Za długa odpowiedź")
                self.receive(line.decode("ascii"))
            if len(self.rx) > 96:
                raise ValueError("Niepełna odpowiedź")
            if self.state in ("STOP", "Ruch") and self.clock() >= self.next_poll:
                self.send("<P>" if self.state == "STOP" else "<V>")
                self.next_poll = self.clock() + 0.15
        except (OSError, ValueError) as exc:
            self.close(str(exc))

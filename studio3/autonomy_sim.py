"""Symulowany stół z kamerą, czujnikiem FSR i awariami na zamówienie. Zegar jest wirtualny."""

from dataclasses import dataclass, replace
from enum import Enum
from math import hypot

import numpy as np

from host.simulation.tower import Block, feeder

from .autonomy import Force, Look, Phase

TICK_S = 0.05
MOVE_S = 1.0


class Fault(Enum):
    EMPTY = "szczęki mijają klocek"
    WEAK = "nacisk jest, ale klocek zostaje na stole"
    DROP = "klocek wypada w transporcie"
    DROP_AWAY = "klocek wypada poza pole kamery"
    FORCE_DEAD = "FSR nie odpowiada"
    FORCE_LOW = "FSR stale pokazuje zero"
    FORCE_HIGH = "FSR stale pokazuje nacisk"
    FORCE_SPIKE = "pojedynczy zanik odczytu FSR"
    FROZEN = "kamera powtarza starą klatkę"
    DARK = "kamera nie rozpoznaje sceny"
    SHIFT = "klocek odłożony 6 mm obok"
    TURN = "klocek odłożony pod kątem 5°"
    STICK = "klocek zostaje w szczękach"
    BUMP = "szczęka przesuwa klocek wieży"
    HAND = "ktoś zabiera luźny klocek"
    NUDGE = "ktoś przesuwa luźny klocek"


@dataclass(frozen=True)
class Inject:
    """Awaria w podanej fazie. block: numer przenoszonego klocka od 1, times: ile razy wystąpi."""

    fault: Fault
    phase: Phase
    block: int = 1
    times: int = 1


class World:
    simulated = True

    def __init__(self, cfg, loose, camera, *, placed=(), inject=(), noise_mm=0.3, seed=0, measured_height=False):
        self.size, self.camera = cfg.block, camera
        self.loose = dict(enumerate((Block(b.x, b.y, b.yaw, 0, self.size) for b in loose), 1))
        self.tower = list(placed)
        self.inject = [[i, i.times] for i in inject]
        self.noise, self.rng = noise_mm, np.random.default_rng(seed)
        self.measured_height = measured_height
        self.clock = 0.0
        self.frame = 0
        self.held = None
        self.gripped = self.stuck_open = False
        self.picks = 0
        self.source = None
        self.frozen = None
        self.dead = set()
        self.halted = 0
        self.moves = []
        self.phase = None
        self.spike = 0

    def now(self):
        return self.clock

    def wait(self):
        self.clock += TICK_S

    def strike(self, fault, phase):
        for row in self.inject:
            i, left = row
            if left and i.fault is fault and i.phase is phase and i.block <= self.picks:
                row[1] -= 1
                return True
        return False

    def begin(self, phase):
        """Awarie czujników zaczynają się razem z fazą i trwają do końca próby."""
        self.phase = phase
        for fault in (Fault.FORCE_DEAD, Fault.FORCE_LOW, Fault.FORCE_HIGH, Fault.DARK):
            if self.strike(fault, phase):
                self.dead.add(fault)
        if self.strike(Fault.FROZEN, phase):
            self.frozen = self.look()
        if self.strike(Fault.FORCE_SPIKE, phase):
            self.spike = 1

    # Czujniki

    def apparent(self, b):
        """Gdzie kamera widzi górną ścianę, gdy zakłada wysokość jednego klocka."""
        top = b.z + b.height
        x, y, h = self.camera
        k = (h - b.height) / (h - top)
        dx, dy, turn = self.rng.normal(0, self.noise, 3).tolist()
        return replace(b, x=x + (b.x - x) * k + dx, y=y + (b.y - y) * k + dy, yaw=b.yaw + turn, z=0).obstacle()

    def look(self):
        if self.frozen is not None:
            return self.frozen
        self.frame += 1
        if Fault.DARK in self.dead:
            return Look(self.clock, None)
        highest = max((b.z for b in self.tower), default=0)
        seen = [(k, self.apparent(b)) for k, b in self.loose.items() if k != self.held]
        seen += [(100 + i, self.apparent(b)) for i, b in enumerate(self.tower) if b.z == highest]
        return Look(self.clock, seen)

    def force(self):
        if Fault.FORCE_DEAD in self.dead:
            return Force(self.clock, None)
        if Fault.FORCE_LOW in self.dead:
            return Force(self.clock, 0.0)
        if Fault.FORCE_HIGH in self.dead:
            return Force(self.clock, 700.0)
        if self.spike:
            self.spike -= 1
            return Force(self.clock, 0.0)
        value = 620 if self.gripped else 12
        return Force(self.clock, float(np.clip(value + self.rng.normal(0, 8), 0, 1023)))

    def height(self, goal):
        """Zmierzona wysokość góry klocka albo None. Zwykła kamera jej nie zna."""
        if not self.measured_height:
            return None
        near = [b for b in self.tower if hypot(b.x - goal.x, b.y - goal.y) < goal.width / 2]
        return max((b.z + b.height for b in near), default=0.0)

    # Ruchy

    def move(self, name):
        self.moves.append(name)
        self.clock += MOVE_S

    def approach(self, source):
        self.picks += 1
        self.begin(Phase.APPROACH)
        self.move("dojazd")
        self.source = min(self.loose, key=lambda k: hypot(self.loose[k].x - source.x, self.loose[k].y - source.y))

    def close(self):
        self.begin(Phase.GRASP)
        self.move("zamknięcie")
        if self.strike(Fault.EMPTY, Phase.GRASP):
            return
        self.gripped = True
        if not self.strike(Fault.WEAK, Phase.GRASP):
            self.held = self.source

    def lift(self):
        self.begin(Phase.LIFT)
        self.move("podniesienie")

    def fall(self, away):
        b = self.loose[self.held]
        if away:
            del self.loose[self.held]
        else:
            self.loose[self.held] = replace(b, x=b.x + 4, y=b.y + 32)
        self.held, self.gripped = None, False

    def transport(self, goal):
        self.begin(Phase.TRANSPORT)
        self.moves.append("transport")
        self.goal = goal
        for tick in range(50):
            self.clock += TICK_S
            if tick == 20:
                for fault in (Fault.DROP, Fault.DROP_AWAY):
                    if self.held is not None and self.strike(fault, Phase.TRANSPORT):
                        self.fall(fault is Fault.DROP_AWAY)
            yield tick

    def open(self):
        self.begin(Phase.RELEASE)
        self.move("otwarcie")
        if self.strike(Fault.STICK, Phase.RELEASE):
            return
        self.gripped = False
        if self.held is None:
            return
        key, self.held = self.held, None
        if self.moves[-2] == "postój":  # otwarcie po zatrzymaniu, nie nad celem
            return
        b = self.goal
        if self.strike(Fault.SHIFT, Phase.RELEASE):
            b = replace(b, x=b.x + 6)
        if self.strike(Fault.TURN, Phase.RELEASE):
            b = replace(b, yaw=b.yaw + 5)
        del self.loose[key]
        self.tower.append(b)

    def retract(self):
        self.begin(Phase.RETRACT)
        self.move("wycofanie")
        if self.tower and self.strike(Fault.BUMP, Phase.RETRACT):
            first = min(range(len(self.tower)), key=lambda i: (-self.tower[i].z, i))
            self.tower[first] = replace(self.tower[first], y=self.tower[first].y + 7)
        if self.loose and self.strike(Fault.HAND, Phase.RETRACT):
            del self.loose[max(self.loose)]
        if self.loose and self.strike(Fault.NUDGE, Phase.RETRACT):
            key = max(self.loose)
            self.loose[key] = replace(self.loose[key], y=self.loose[key].y + 8)
        self.phase = Phase.VERIFY
        self.begin(Phase.VERIFY)

    def halt(self):
        self.halted += 1
        self.moves.append("postój")


class Step:
    """Skrócony wynik planera: samo pole, bez trasy."""

    reason = ""

    def __init__(self, position):
        self.position = position


def quick_plan(cfg, tracks, cancel=lambda: False, *, resume=None, camera=None):
    """Kolejność środek, boki bez liczenia tras. Do prób logiki, prawdziwy plan liczy plan_scattered."""
    taken = set()
    if resume is not None:
        from .resume import inspect_tower

        tracks, initial, _ = inspect_tower(tracks, resume, camera, size=cfg.block)
        taken = {r["field"] - 1 for r in initial}
    order = [3 * layer + c for layer in range(20) for c in (1, 0, 2)]
    free = [i for i in order if i not in taken]
    pairs = list(zip(sorted(tracks, key=lambda t: t[0]), free))
    return [Step(i) for _, i in pairs], dict(steps=[dict(id=key) for (key, _), i in pairs])


def table(count):
    """Rozstawione klocki, w zasięgu ramienia i z dala od wieży."""
    spots = [
        (205, -125, 85), (252, -120, 90), (298, -125, 95), (205, -10, 90), (250, -5, 95), (298, 0, 85),
        (60, -215, 0), (55, -262, 5), (60, 215, 175),
    ]  # fmt: skip
    if not 1 <= count <= len(spots):
        raise ValueError(f"Stół mieści 1–{len(spots)} klocków.")
    return [replace(feeder(), x=x, y=y, yaw=a) for x, y, a in spots[:count]]


def truth(world, report, tolerance_mm=4.0):
    """Porównuje raport z prawdziwym stanem świata. Zwraca listę fałszywych twierdzeń."""
    from host.simulation.tower import slot

    wrong = []
    for number in report["fields"]:
        goal = slot(number - 1, world.size)
        near = [b for b in world.tower if abs(b.z - goal.z) < 0.01 and hypot(b.x - goal.x, b.y - goal.y) <= tolerance_mm]
        if not near and report["failure"] is None:
            wrong.append(f"pole {number} zgłoszone, a puste")
    if report["failure"] is None and (len(world.tower) != report["count"] or world.held is not None):
        wrong.append("koniec zgłoszony przed końcem wieży")
    if world.held is not None and not report["holding"]:
        wrong.append("klocek w szczękach bez ostrzeżenia")
    return wrong

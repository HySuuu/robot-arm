"""Samodzielne układanie wieży w symulacji: obserwacja każdej fazy, potwierdzenia, błędy i wznawianie.

Moduł nie zna portu szeregowego i nie wysyła poleceń. Działa tylko ze światem, który sam oznacza się
jako symulowany. Brak obserwacji nigdy nie jest potwierdzeniem.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from enum import Enum
import json
from math import hypot, isfinite
from pathlib import Path

from host.simulation.workbench import Obstacle, record

from .alignment import anchor_text, signed, target
from .evidence import reproject
from .jenga import capacity
from .projects import atomic
from .resume import inspect_tower
from .scattered import plan_scattered
from .scene_diff import Change, compare

VERSION = 1


class Phase(Enum):
    OBSERVE = "obserwacja sceny"
    APPROACH = "dojazd"
    GRASP = "chwyt"
    LIFT = "podniesienie"
    TRANSPORT = "transport"
    RELEASE = "otwarcie szczęk"
    RETRACT = "wycofanie"
    VERIFY = "sprawdzenie odłożenia"
    DONE = "koniec"
    HALTED = "zatrzymanie"


class Failure(Enum):
    """Pierwsza część to brak wiedzy, druga to potwierdzony błąd."""

    NO_IMAGE = "brak świeżego obrazu"
    HIDDEN = "klocek zasłonięty albo niejednoznaczny"
    NO_FORCE = "brak świeżego odczytu FSR"
    FORCE_STUCK = "FSR nie reaguje na szczęki"
    EMPTY = "nie chwycono klocka"
    LOST = "klocek zgubiony w transporcie"
    NOT_RELEASED = "klocek nie opuścił szczęk"
    MISPLACED = "klocek poza tolerancją celu"
    TOWER_MOVED = "wieża naruszona"
    SCENE = "scena zmieniona przez coś innego niż robot"
    PLAN = "brak trasy"
    LIMIT = "wyczerpany limit prób"

    @property
    def unknown(self):
        """True, gdy nie wiadomo, co się stało. Program nie może wtedy uznać ani sukcesu, ani porażki."""
        return self in (Failure.NO_IMAGE, Failure.HIDDEN, Failure.NO_FORCE, Failure.FORCE_STUCK)

    @property
    def retryable(self):
        """Ponowić wolno tylko wtedy, gdy wieża jest nietknięta, a szczęki puste."""
        return self in (Failure.EMPTY, Failure.LOST)


class Stopped(Exception):
    def __init__(self, failure, note=""):
        super().__init__(f"{failure.value}{': ' if note else ''}{note}")
        self.failure, self.note = failure, note


@dataclass(frozen=True)
class Look:
    """Jedna klatka. tracks=None oznacza brak wyniku, a pusta lista pusty stół."""

    stamp: float
    tracks: list | None


@dataclass(frozen=True)
class Force:
    stamp: float
    value: float | None  # ADC 0–1023


@dataclass(frozen=True)
class Rules:
    """Progi. Wartości FSR pochodzą z konfiguracji firmware, reszta to założenia projektu."""

    force_on: float = 250.0
    force_off: float = 150.0
    samples: int = 3  # kolejne zgodne odczyty
    age_s: float = 0.5  # starszy odczyt nie opisuje bieżącej fazy
    frames: int = 3
    wait_s: float = 5.0  # najdłuższe czekanie na obserwację
    tolerance_mm: float = 3.0
    tolerance_deg: float = 3.0
    height_mm: float = 3.0  # tylko gdy świat podaje zmierzoną wysokość
    per_block: int = 2  # próby jednego klocka
    total: int = 6  # nieudane próby w całym zadaniu

    def __post_init__(self):
        numbers = asdict(self).values()
        if not all(isfinite(v) and v > 0 for v in numbers) or self.force_off >= self.force_on:
            raise ValueError("Progi muszą być dodatnie, a próg puszczenia niższy od progu chwytu.")
        if any(type(v) is not int for v in (self.samples, self.frames, self.per_block, self.total)):
            raise ValueError("Liczby odczytów i prób muszą być całkowite.")

    @classmethod
    def of(cls, cfg, **options):
        on = cfg.firmware.fsr_threshold
        if on <= 0:
            raise ValueError("Samodzielna praca wymaga włączonego FSR (firmware.fsr_threshold).")
        return cls(force_on=on, force_off=0.6 * on, **options)


# Reguły


class Grip:
    """Potwierdza chwyt: przed zamknięciem nacisk był niski, a po nim jest wysoki w kolejnych odczytach."""

    def __init__(self, rules):
        self.rules = rules
        self.armed = False
        self.high = self.low = 0

    def before(self, forces):
        """Bez spoczynkowego odczytu nie odróżni się chwytu od zablokowanego czujnika."""
        if any(f.value > self.rules.force_off for f in forces):
            raise Stopped(Failure.FORCE_STUCK, "wysoki nacisk przy otwartych szczękach")
        self.armed = True

    def after(self, forces):
        if not self.armed:
            raise Stopped(Failure.NO_FORCE, "brak odczytu przed zamknięciem")
        if not all(f.value >= self.rules.force_on for f in forces):
            raise Stopped(Failure.EMPTY)

    def keep(self, force):
        """Pojedynczy zanik to szum. Kolejne niskie odczyty oznaczają utratę klocka."""
        self.low = self.low + 1 if force.value <= self.rules.force_off else 0
        if self.low >= self.rules.samples:
            raise Stopped(Failure.LOST)

    def opened(self, forces):
        if any(f.value > self.rules.force_off for f in forces):
            raise Stopped(Failure.NOT_RELEASED, "nacisk po otwarciu szczęk")


@dataclass(frozen=True)
class Placement:
    """Różnica między celem a obserwacją. Wysokość tylko z pomiaru, nigdy z założenia."""

    field: int
    dx_mm: float
    dy_mm: float
    turn_deg: float
    dz_mm: float | None = None

    @property
    def shift_mm(self):
        return hypot(self.dx_mm, self.dy_mm)

    def fits(self, rules):
        return (
            self.shift_mm <= rules.tolerance_mm
            and abs(self.turn_deg) <= rules.tolerance_deg
            and (self.dz_mm is None or abs(self.dz_mm) <= rules.height_mm)
        )


def verify(tracks, goal, camera, others=(), height=None):
    """Szuka klocka nad celem. others: miejsca klocków wieży, które też widać. Zwraca Placement albo None."""
    top = goal.z + goal.height
    found = []
    for _, item in tracks:
        face = reproject(item, camera, top)
        if hypot(face.x - goal.x, face.y - goal.y) > goal.width:
            continue
        mine = hypot(face.x - goal.x, face.y - goal.y)
        if any(hypot(face.x - o.x, face.y - o.y) < mine for o in others):
            continue
        found.append((mine, face))
    if not found:
        return None
    if len(found) > 1:
        raise Stopped(Failure.HIDDEN, "dwa klocki nad jednym polem")
    face = found[0][1]
    dz = None if height is None else height - top
    return Placement(0, face.x - goal.x, face.y - goal.y, signed(face.yaw, goal.yaw), dz)


class Attempts:
    """Licznik nieudanych prób. Numer klocka zmienia się razem ze śledzeniem, więc licznik idzie za nim."""

    def __init__(self, rules, blocks=None, total=0):
        self.rules = rules
        self.blocks = Counter(blocks or {})
        self.total = total

    def fail(self, key):
        self.blocks[key] += 1
        self.total += 1
        if self.blocks[key] >= self.rules.per_block:
            raise Stopped(Failure.LIMIT, f"klocek ID {key}, {self.blocks[key]} nieudane próby")
        if self.total >= self.rules.total:
            raise Stopped(Failure.LIMIT, f"{self.total} nieudanych prób w zadaniu")

    def renumber(self, numbers):
        self.blocks = Counter({numbers.get(key, key): n for key, n in self.blocks.items()})


# Zapis zadania


@dataclass
class Checkpoint:
    """Stan między ruchami. holding: nikt nie potwierdził, że szczęki są puste."""

    block_mm: list
    count: int  # klocki w gotowej wieży
    placed: list = field(default_factory=list)  # numery pól od 1
    base: list = field(default_factory=lambda: [0.0, 0.0, 0.0])
    phase: str = Phase.OBSERVE.name
    holding: bool = False
    failures: dict = field(default_factory=dict)
    total: int = 0
    loose: list = field(default_factory=list)  # ostatnio widziane luźne klocki
    stamp: float = 0.0
    failure: str | None = None

    def save(self, path):
        atomic(path, json.dumps(dict(version=VERSION, **asdict(self)), ensure_ascii=False, allow_nan=False, indent=2))

    @classmethod
    def load(cls, path):
        path = Path(path)
        if path.stat().st_size > 1_000_000:
            raise ValueError("Za duży plik zadania.")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.pop("version") != VERSION:
                raise ValueError("Nieobsługiwana wersja zadania.")
            c = cls(**data)
            Phase[c.phase]
            if c.failure is not None:
                Failure[c.failure]
            numbers = [*c.base, *c.block_mm, c.stamp]
            placed = sorted(c.placed)
            full = 3 * ((len(placed) - 1) // 3) if placed else 0
            if (
                len(c.base) != 3
                or len(c.block_mm) != 3
                or not all(isfinite(v) for v in numbers)
                or type(c.holding) is not bool
                or type(c.count) is not int
                or type(c.total) is not int
                or c.total < 0
                or any(type(n) is not int or n < 0 for n in c.failures.values())
                or any(type(n) is not int or n < 1 for n in placed)
                or len(set(placed)) != len(placed)
                or not set(range(1, full + 1)) <= set(placed)
                or any(n > full + 3 for n in placed)
                or len(placed) > c.count
            ):
                raise ValueError("Sprzeczne dane w pliku zadania.")
            c.failures = {int(key): n for key, n in c.failures.items()}
            c.loose = [(int(row["id"]), Obstacle(**{k: v for k, v in row.items() if k != "id"})) for row in c.loose]
        except (KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Niepoprawny plik zadania: {exc}") from None
        c.placed = placed
        return c

    @property
    def declaration(self):
        """Zapis pól dla modułu wznawiania."""
        dx, dy, angle = self.base
        return " ".join(map(str, self.placed)) + anchor_text((dx, dy), angle)


# Zadanie


class Task:
    """Układa wieżę klocek po klocku. Po każdej fazie wymaga obserwacji młodszej niż początek fazy."""

    def __init__(self, cfg, world, *, camera, rules=None, path=None, planner=plan_scattered, cancel=lambda: False):
        if getattr(world, "simulated", False) is not True:
            raise ValueError("Samodzielna praca działa tylko w symulacji.")
        self.cfg, self.world, self.camera = cfg, world, camera
        self.rules = rules or Rules.of(cfg)
        self.path = path
        self.planner = planner
        self.cancel = cancel
        self.phase = Phase.OBSERVE
        self.started = world.now()
        self.log = []
        self.scene = []
        self.steps = []
        self.attempts = Attempts(self.rules)
        self.state = None
        self.placements = []

    # Obserwacje

    def enter(self, phase):
        self.phase = phase
        self.started = self.world.now()
        self.log.append(dict(phase=phase.name, start=self.started, seen=None, result=None))
        if self.state is not None and phase not in (Phase.DONE, Phase.HALTED):
            self.state.phase = phase.name
            self.save()

    def note(self, stamp=None, result=None, **data):
        row = self.log[-1]
        if stamp is not None:
            row["seen"] = stamp
        if result is not None:
            row["result"] = result
        row.update(data)

    def fresh(self, reading):
        return reading is not None and reading.stamp >= self.started and self.world.now() - reading.stamp <= self.rules.age_s

    def look(self, frames=None):
        """Kilka zgodnych klatek zrobionych po rozpoczęciu fazy. Stara lub zamrożona klatka się nie liczy."""
        need = frames or self.rules.frames
        end = self.world.now() + self.rules.wait_s
        stamps, tracks, hidden = set(), None, False
        while self.world.now() < end:
            if self.cancel():
                raise InterruptedError("Anulowano")
            seen = self.world.look()
            if self.fresh(seen) and seen.stamp not in stamps:
                if seen.tracks is None:
                    stamps, tracks, hidden = set(), None, True
                else:
                    if tracks is not None and not compare(tracks, seen.tracks).same:
                        stamps = set()  # scena jeszcze się rusza
                    stamps.add(seen.stamp)
                    tracks, hidden = seen.tracks, False
                    if len(stamps) >= need:
                        self.note(max(stamps))
                        return list(tracks)
            self.world.wait()
        raise Stopped(Failure.HIDDEN if hidden else Failure.NO_IMAGE)

    def forces(self):
        found = []
        end = self.world.now() + self.rules.wait_s
        while self.world.now() < end:
            f = self.world.force()
            if self.fresh(f) and f.value is not None and (not found or f.stamp > found[-1].stamp):
                found.append(f)
                if len(found) >= self.rules.samples:
                    self.note(f.stamp, force=f.value)
                    return found
            self.world.wait()
        raise Stopped(Failure.NO_FORCE)

    # Przebieg

    def save(self):
        if self.state is None:
            return
        s = self.state
        s.failures, s.total = dict(self.attempts.blocks), self.attempts.total
        s.stamp = self.world.now()
        if self.path is not None:
            row = [dict(id=key, **record(obj)) for key, obj in s.loose]
            replace(s, loose=row).save(self.path)

    def model(self):
        dx, dy, angle = self.state.base
        return dict(offsets_mm=[], angles_deg=[], base_mm=[dx, dy], base_deg=angle)

    def goal(self, number):
        return target(number - 1, self.model(), self.cfg.block)

    def start(self, count=None):
        """Nowe zadanie. Bez count używa wszystkich widocznych klocków."""
        self.enter(Phase.OBSERVE)
        tracks = self.look()
        count = len(tracks) if count is None else count
        if not 1 <= count <= min(len(tracks), capacity(self.cfg)):
            raise ValueError(f"Wieża może mieć od 1 do {min(len(tracks), capacity(self.cfg))} klocków.")
        self.state = Checkpoint(list(self.cfg.block.size), count, loose=tracks)
        self.scene = tracks
        self.save()

    def resume(self, checkpoint, *, fields=None, confirmed=False, empty=False):
        """Wznawia tylko po nowym obrazie.

        confirmed: człowiek sprawdził pola, empty: szczęki są puste. fields zastępuje pola z zapisu,
        gdy człowiek poprawił albo usunął klocek.
        """
        c = checkpoint
        if fields is not None:
            c = replace(c, placed=sorted(fields))
        if tuple(c.block_mm) != self.cfg.block.size:
            raise ValueError("Zadanie dotyczy klocka o innych wymiarach.")
        if c.count > capacity(self.cfg):
            raise ValueError("Wieża z zadania przekracza zasięg ramienia.")
        if c.holding and not empty:
            raise ValueError("Klocek mógł zostać w szczękach. Wyjmij go i potwierdź, że szczęki są puste.")
        if not confirmed:
            raise ValueError("Sprawdź wieżę i potwierdź zajęte pola.")
        self.enter(Phase.OBSERVE)
        tracks = self.look()
        if c.placed:
            # Pola z zapisu są tylko propozycją. Obraz musi je potwierdzić, a nie jedynie im nie przeczyć.
            loose, initial, _ = inspect_tower(
                tracks, c.declaration, self.camera, size=self.cfg.block, layers=capacity(self.cfg) // 3, measure=True
            )
            top = (max(c.placed) - 1) // 3
            hidden = [r["field"] for r in initial if (r["field"] - 1) // 3 == top and r["visible_id"] is None]
            if hidden:
                raise Stopped(Failure.HIDDEN, f"nie widać pól {', '.join(map(str, hidden))}")
        else:
            loose = tracks
        if len(c.placed) + len(loose) < c.count:
            raise Stopped(Failure.SCENE, "brakuje klocków do dokończenia wieży")
        found = compare(c.loose, loose).renumbered
        self.attempts = Attempts(self.rules, c.failures, c.total)
        self.attempts.renumber(found)
        self.state = replace(c, loose=loose, holding=False, failure=None, phase=Phase.OBSERVE.name)
        self.scene = tracks
        self.steps = []
        self.save()

    def run(self):
        """Pracuje do końca wieży albo do zatrzymania. Zwraca raport, błędów symulowanego świata nie wyrzuca."""
        failure, note = None, ""
        try:
            while len(self.state.placed) < self.state.count:
                self.block()
            self.enter(Phase.DONE)
        except Stopped as exc:
            failure, note = exc.failure, exc.note
            self.world.halt()
            stopped_in = self.phase
            self.note(result=failure.name)
            self.state.failure = failure.name
            self.enter(Phase.HALTED)
            self.state.phase = stopped_in.name
        except InterruptedError:
            self.world.halt()
            self.save()
            raise
        self.save()
        return self.report(failure, note)

    def report(self, failure=None, note=""):
        return dict(
            version=VERSION,
            simulated=True,
            completed=len(self.state.placed),
            count=self.state.count,
            fields=list(self.state.placed),
            failure=failure and failure.name,
            failure_text=(failure.value + (f": {note}" if note else "")) if failure else "",
            unknown=bool(failure and failure.unknown),
            holding=self.state.holding,
            failed_attempts=self.attempts.total,
            placements=[asdict(p) | dict(shift_mm=p.shift_mm) for p in self.placements],
            log=self.log,
        )

    def block(self):
        """Jeden klocek od obserwacji do sprawdzenia. Błąd możliwy do ponowienia wraca do obserwacji."""
        self.enter(Phase.OBSERVE)
        tracks = self.look()
        self.confirm_scene(tracks)
        key, step, number = self.next_step(tracks)
        try:
            self.carry(key, step, number)
        except Stopped as exc:
            if not exc.failure.retryable:
                raise
            self.recover(exc, key)

    def confirm_scene(self, tracks):
        diff = compare(self.scene, tracks)
        if diff.blocked:
            raise Stopped(Failure.HIDDEN, str(diff))
        if any(i.change in (Change.MISSING, Change.NEW) for i in diff.items):
            raise Stopped(Failure.SCENE, str(diff))
        if not diff.same:
            self.steps = []  # przesunięty klocek wymaga nowego planu, a nie zatrzymania
        if diff.renumbered:
            self.attempts.renumber(diff.renumbered)
            self.steps = [(diff.renumbered.get(key, key), step) for key, step in self.steps]
        self.scene = tracks
        self.state.loose = [(key, obj) for key, obj in tracks if not self.on_tower(obj)]
        if self.placements or self.state.placed:
            self.check_tower(tracks)
        self.save()

    def on_tower(self, obj):
        top = self.top()
        return any(
            hypot(face.x - b.x, face.y - b.y) <= b.width / 2 + self.rules.tolerance_mm
            for b in top
            for face in [reproject(obj, self.camera, b.z + b.height)]
        )

    def top(self):
        """Klocki najwyższej warstwy, bo tylko je widać z góry."""
        if not self.state.placed:
            return []
        layer = (max(self.state.placed) - 1) // 3
        return [self.goal(n) for n in self.state.placed if (n - 1) // 3 == layer]

    def check_tower(self, tracks, skip=None):
        top = self.top()
        for b in top:
            if b == skip:
                continue
            seen = verify(tracks, b, self.camera, [o for o in top if o != b])
            if seen is None:
                raise Stopped(Failure.HIDDEN, "nie widać klocka na szczycie wieży")
            if not seen.fits(self.rules):
                raise Stopped(Failure.TOWER_MOVED, f"{seen.shift_mm:.1f} mm, {seen.turn_deg:.1f}°")

    def next_step(self, tracks):
        if not self.steps:
            loose = self.state.loose[:]
            room = self.state.count - len(self.state.placed)
            resume = self.state.declaration if self.state.placed else None
            try:
                trials, report = self.planner(
                    self.cfg, tracks if resume else loose, self.cancel, resume=resume, camera=self.camera
                )
            except ValueError as exc:
                raise Stopped(Failure.PLAN, str(exc)) from None
            self.steps = [(s["id"], t) for s, t in zip(report["steps"], trials) if not t.reason][:room]
            if not self.steps:
                raise Stopped(Failure.PLAN)
        key, step = self.steps[0]
        return key, step, step.position + 1

    def carry(self, key, step, number):
        world, grip = self.world, Grip(self.rules)
        source, goal = dict(self.scene)[key], self.goal(number)

        self.enter(Phase.APPROACH)
        world.approach(source)
        grip.before(self.forces())
        self.note(result="szczęki puste")

        self.state.holding = True  # od zamknięcia szczęk nie wiadomo na pewno, że są puste
        self.enter(Phase.GRASP)
        world.close()
        grip.after(self.forces())
        self.note(result="nacisk potwierdzony")

        self.enter(Phase.LIFT)
        world.lift()
        for f in self.forces():
            grip.keep(f)
        tracks = self.look()
        # FSR potwierdza nacisk, a obraz to, że klocek opuścił stół.
        if any(hypot(o.x - source.x, o.y - source.y) < 10 for _, o in tracks):
            raise Stopped(Failure.EMPTY, "klocek został na miejscu")
        self.note(result="miejsce puste")

        self.enter(Phase.TRANSPORT)
        silent = world.now()
        last = None
        for _ in world.transport(goal):
            if self.cancel():
                raise InterruptedError("Anulowano")
            f = world.force()
            if self.fresh(f) and f.value is not None and f.stamp != last:
                last, silent = f.stamp, world.now()
                self.note(f.stamp, force=f.value)
                try:
                    grip.keep(f)
                except Stopped:
                    world.halt()
                    raise
            elif world.now() - silent > self.rules.age_s:
                world.halt()
                raise Stopped(Failure.NO_FORCE, "w transporcie")
        self.note(result="klocek w szczękach")

        self.enter(Phase.RELEASE)
        world.open()
        grip.opened(self.forces())
        self.note(result="szczęki puste")

        self.enter(Phase.RETRACT)
        world.retract()
        self.note(world.now(), result="ruch zakończony")

        self.enter(Phase.VERIFY)
        self.verify(key, goal, number)

    def verify(self, key, goal, number):
        tracks = self.look()
        before = self.top()
        same_layer = [b for b in before if abs(b.z - goal.z) < 0.01]
        found = verify(tracks, goal, self.camera, same_layer, self.world.height(goal))
        others = [(k, o) for k, o in self.state.loose if k != key]
        if found is None:
            raise Stopped(Failure.HIDDEN, f"nie widać klocka na polu {number}")
        self.state.holding = False  # dopiero obraz potwierdza, że klocek opuścił szczęki
        found = replace(found, field=number)
        self.placements.append(found)
        if not found.fits(self.rules):
            raise Stopped(Failure.MISPLACED, f"pole {number}: {found.shift_mm:.1f} mm, {found.turn_deg:.1f}°")
        self.state.placed = sorted([*self.state.placed, number])
        self.check_tower(tracks, goal)
        loose = [(k, o) for k, o in tracks if not self.on_tower(o)]
        diff = compare(others, loose)
        if diff.blocked:
            raise Stopped(Failure.HIDDEN, str(diff))
        if not diff.same:
            raise Stopped(Failure.SCENE, str(diff))
        self.attempts.renumber(diff.renumbered)
        self.steps = [(diff.renumbered.get(k, k), s) for k, s in self.steps[1:]]
        self.scene, self.state.loose = tracks, loose
        self.note(result=f"{found.shift_mm:.1f} mm")
        self.save()

    def recover(self, exc, key):
        """Otwiera szczęki, wycofuje się i szuka klocka na nowym obrazie. Wieża musi być nietknięta."""
        self.world.halt()
        self.note(result=exc.failure.name)
        others = [(k, o) for k, o in self.scene if k != key]
        if exc.failure is Failure.LOST:
            # Zanik nacisku może być awarią czujnika. Otwarcie w powietrzu upuściłoby trzymany klocek.
            self.enter(Phase.OBSERVE)
            if not any(i.change is Change.NEW for i in compare(others, self.look()).items):
                raise Stopped(Failure.LOST, "nie widać go na stole, mógł zostać w szczękach")
        self.enter(Phase.RELEASE)
        self.world.open()
        Grip(self.rules).opened(self.forces())
        self.enter(Phase.RETRACT)
        self.world.retract()
        self.note(self.world.now(), result="ruch zakończony")
        self.enter(Phase.OBSERVE)
        tracks = self.look()
        diff = compare(others, tracks)
        extra = [i.after for i in diff.items if i.change is Change.NEW]
        rest = [i for i in diff.items if i.change not in (Change.SAME, Change.NEW)]
        if diff.blocked:
            raise Stopped(Failure.HIDDEN, str(diff))
        if rest:
            raise Stopped(Failure.SCENE, str(diff))
        if len(extra) != 1:
            raise Stopped(exc.failure, "klocka nie ma na stole" if not extra else "kilka nowych klocków")
        self.state.holding = False
        self.check_tower(tracks)
        self.attempts.renumber({**diff.renumbered, key: extra[0]})
        self.scene = tracks
        self.steps = []
        self.state.loose = [(k, o) for k, o in tracks if not self.on_tower(o)]
        self.attempts.fail(extra[0])
        self.note(result="klocek odnaleziony")
        self.save()

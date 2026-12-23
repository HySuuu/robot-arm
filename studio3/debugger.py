"""Debugger programów z edytora graficznego: praca krokowa, punkty kontrolne, ślad i porównanie. Bez Qt.

Ten sam program, dane i ziarno dają ten sam ślad. Fizyka działa ze stałym krokiem.
"""

import csv
from dataclasses import asdict, dataclass, field
import io
import json
from math import isfinite

import numpy as np

from host.simulation.workbench import Obstacle

from .flow import (
    DT,
    FORCE,
    MAX_STEPS,
    SENSORS,
    UNIT,
    FlowError,
    Machine,
    Sensors,
    Step,
    from_data,
    parse,
    show,
    to_data,
    used,
)
from .trajectory import check_pose

FORMAT, VERSION = "robotarm-run", 1
END, BREAK, STEP, FAILED = "koniec programu", "punkt przerwania", "krok", "błąd"
MAX_POINTS = 50  # punkty kontrolne trzymane w pamięci
MAX_FILE = 64_000_000


class Noisy(Sensors):
    """Przebiegi z tabeli z szumem. Szum zależy tylko od ziarna, czujnika i chwili, więc powrót go nie zmienia."""

    def __init__(self, tracks=None, noise=None, seed=0):
        super().__init__(tracks)
        self.noise = {k: float(v) for k, v in (noise or {}).items() if v}
        self.seed = seed
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("Ziarno musi być liczbą całkowitą od 0 do 4294967295")
        for name, sigma in self.noise.items():
            if name not in ("nacisk", "odległość") or not isfinite(sigma) or not 0 < sigma <= 1000:
                raise ValueError(f"Błędny szum czujnika „{name}”")

    def at(self, name, seconds):
        value = super().at(name, seconds)
        if name not in self.noise:
            return value
        key = [self.seed, list(SENSORS).index(name), round(seconds / DT)]
        value += float(np.random.default_rng(key).normal(0, self.noise[name]))
        return min(1023.0, max(0.0, value)) if SENSORS[name] == FORCE else max(0.0, value)


class Live:
    """Czujniki przy włączonej fizyce: @klocek mówi, czy obie szczęki dotykają klocka. Reszta z tabeli."""

    def __init__(self, table, world):
        self.table, self.world = table, world

    def at(self, name, seconds):
        return float(self.world.holding()) if name == "klocek" else self.table.at(name, seconds)


@dataclass(frozen=True)
class Entry:
    """Jedna wykonana instrukcja, kąty po niej i położenie klocków."""

    step: Step
    q: tuple
    bodies: tuple = ()


@dataclass(frozen=True)
class Setup:
    """Wszystko, co wyznacza przebieg. Zapisany razem ze śladem pozwala go powtórzyć."""

    program: dict
    start: tuple
    clips: dict = field(default_factory=dict)
    sensors: dict = field(default_factory=dict)
    noise: dict = field(default_factory=dict)
    seed: int = 0
    objects: tuple | None = None  # None wyłącza fizykę


@dataclass(frozen=True)
class Outcome:
    """Wynik jednego polecenia. Klatki sprzed błędu też trzeba pokazać."""

    frames: list
    entries: list
    reason: str
    error: FlowError | None = None


@dataclass(frozen=True)
class Checkpoint:
    logic: tuple
    count: int
    world: tuple | None


class Debugger:
    def __init__(self, setup, cfg):
        self.setup, self.cfg = setup, cfg
        program = from_data(setup.program)  # własna kopia, edytor nie zmienia jej w trakcie próby
        table = Noisy(setup.sensors, setup.noise, setup.seed)
        self.world = None
        self.machine = Machine(program, cfg, setup.start, setup.clips, table)
        if setup.objects is not None:
            from .flow_world import Blocks

            self.world = Blocks(cfg, setup.start, [Obstacle(**o) for o in setup.objects])
            self.machine.sensors = Live(table, self.world)
        self.breaks = set()
        self.trace = []
        self.points = {}
        self.error = None

    def close(self):
        if self.world is not None:
            self.world.close()
            self.world = None

    # Podgląd

    @property
    def next(self):
        """(podprogram, blok) przed wykonaniem albo None po końcu."""
        return None if self.machine.done else (self.machine.stack[-1].function, self.machine.stack[-1].block)

    def block(self):
        name, key = self.next
        return self.machine.program.functions[name].blocks[key]

    def variables(self):
        """Wiersze (miejsce, nazwa, wartość), od bieżącego podprogramu w górę."""
        rows = []
        for depth in range(len(self.machine.stack) - 1, -1, -1):
            call = self.machine.stack[depth]
            types = self.machine.types[call.function]
            rows += [(call.function, k, show(v, types[k])) for k, v in call.env.items()]
            for key, left in call.loops.items():
                rows.append((call.function, f"pętla {key}", f"zostało {left}"))
        return rows

    def preview(self):
        """Wartości, których użyje następny blok, oraz wynik warunku."""
        if self.next is None:
            return []
        b, rows = self.block(), []
        f = self.machine.program.functions[self.next[0]]
        for label, text, _ in used(f, b, self.machine.program):
            v = parse(text)
            if v.kind == "liczba":
                continue
            try:
                dim = v.dim or self.machine.types[self.next[0]][v.name]
                rows.append((label, text, show(self.machine.value(text), dim)))
            except (ValueError, KeyError) as exc:
                rows.append((label, text, str(exc) if isinstance(exc, ValueError) else "brak wartości"))
        if b.op == "Warunek":
            try:
                rows.append(("Wynik", b.text(), "tak" if self.machine.holds(b) else "nie"))
            except (ValueError, KeyError):
                rows.append(("Wynik", b.text(), "nieznany"))
        return rows

    def places(self):
        return self.world.places() if self.world is not None else ()

    # Praca krokowa

    def step(self):
        """Jedna instrukcja razem z jej ruchem i fizyką."""
        step, frames = self.machine.step()
        if self.world is not None:
            self.world.advance(frames)
        entry = Entry(step, tuple(self.machine.q), self.places())
        self.trace.append(entry)
        return entry, frames

    def go(self, mode="run"):
        """run: do punktu przerwania, over: bez wchodzenia do podprogramu, out: do jego końca, step: jeden blok.

        Punkt przerwania zatrzymuje każdy tryb przed wykonaniem bloku.
        """
        if self.next is None:
            raise ValueError("Program już się skończył. Wróć na początek.")
        frames, entries = [], []
        depth = len(self.machine.stack)
        while True:
            try:
                entry, part = self.step()
            except FlowError as exc:
                self.error = exc
                return Outcome(frames, entries, FAILED, exc)
            self.error = None
            entries.append(entry)
            frames.extend(part)
            now = len(self.machine.stack)
            if self.next is None:
                return Outcome(frames, entries, END)
            if mode == "step" or mode == "over" and now <= depth or mode == "out" and now < depth:
                return Outcome(frames, entries, STEP)
            if self.next in self.breaks:
                return Outcome(frames, entries, BREAK)

    # Punkty kontrolne

    def capture(self):
        return Checkpoint(self.machine.snapshot(), len(self.trace), self.world and self.world.save())

    def recall(self, point):
        self.machine.restore(point.logic)
        del self.trace[point.count :]
        self.error = None
        if self.world is not None:
            self.world.restore(point.world)

    def discard(self, point):
        if self.world is not None:
            self.world.forget(point.world)

    def save(self, name):
        name = name.strip()
        if not name or len(name) > 60:
            raise ValueError("Nazwa punktu musi mieć od 1 do 60 znaków")
        if name in self.points:
            raise ValueError(f"Punkt „{name}” już istnieje")
        if len(self.points) >= MAX_POINTS:
            raise ValueError(f"Dozwolone najwyżej {MAX_POINTS} punktów kontrolnych")
        self.points[name] = self.capture()

    def restore(self, name):
        """Wraca do punktu. Późniejsze punkty zostają, bo dotyczą tego samego programu i danych."""
        self.recall(self.points[name])

    def drop(self, name):
        self.discard(self.points.pop(name))

    def finish(self):
        """Wykonuje resztę programu bez punktów przerwania."""
        keep, self.breaks = self.breaks, set()
        try:
            while self.next is not None and self.go().error is None:
                pass
        finally:
            self.breaks = keep
        return self.trace


def replay(setup, cfg):
    """Powtarza cały przebieg od początku. Zwraca ślad i powód zakończenia."""
    d = Debugger(setup, cfg)
    try:
        return list(d.finish()), END if d.next is None else str(d.error)
    finally:
        d.close()


# Porównanie


@dataclass(frozen=True)
class Tolerance:
    value: float = 1e-6
    angle_deg: float = 1e-6
    body_mm: float = 0.5
    body_deg: float = 0.5


@dataclass(frozen=True)
class Difference:
    index: int  # numer instrukcji od 1
    what: str
    left: str
    right: str

    def __str__(self):
        return f"Instrukcja {self.index} • {self.what}: {self.left} zamiast {self.right}"


def turned(a, b):
    """Kąt między dwoma kwaternionami w stopniach."""
    return float(np.degrees(2 * np.arccos(min(1.0, abs(float(np.dot(a, b)))))))


def differ(a, b, limit):
    """Pierwsza różnica między dwiema instrukcjami: opis i obie wartości albo None."""
    s, t = a.step, b.step
    if (s.function, s.block, s.op) != (t.function, t.block, t.op):
        return "blok", f"{s.function} {s.block} {s.op}", f"{t.function} {t.block} {t.op}"
    if s.depth != t.depth:
        return "poziom wywołania", str(s.depth), str(t.depth)
    if s.env.keys() != t.env.keys():
        return "zmienne", ", ".join(s.env) or "brak", ", ".join(t.env) or "brak"
    for key in s.env:
        if abs(s.env[key] - t.env[key]) > limit.value:
            return f"zmienna {key}", f"{s.env[key]:g}", f"{t.env[key]:g}"
    if abs(s.start_s - t.start_s) > limit.value or s.frames != t.frames:
        return "czas", f"{s.start_s:.2f} s i {s.frames} klatek", f"{t.start_s:.2f} s i {t.frames} klatek"
    for i, (x, y) in enumerate(zip(a.q, b.q), 1):
        if abs(x - y) > limit.angle_deg:
            return f"oś {i}", f"{x:.3f}°", f"{y:.3f}°"
    if len(a.bodies) != len(b.bodies):
        return "liczba klocków", str(len(a.bodies)), str(len(b.bodies))
    for i, (x, y) in enumerate(zip(a.bodies, b.bodies), 1):
        if np.linalg.norm(np.subtract(x[:3], y[:3])) > limit.body_mm:
            return f"klocek {i}", *(f"({v[0]:.1f}, {v[1]:.1f}, {v[2]:.1f}) mm" for v in (x, y))
        if turned(x[3:], y[3:]) > limit.body_deg:
            return f"obrót klocka {i}", f"{turned(x[3:], y[3:]):.2f}°", "0°"
    return None


def compare(left, right, limit=Tolerance()):
    """Pierwsza różnica między śladami albo None. left to bieżący, right to wzorcowy."""
    for i, (a, b) in enumerate(zip(left, right), 1):
        if found := differ(a, b, limit):
            return Difference(i, *found)
    if len(left) != len(right):
        n = min(len(left), len(right))
        rest = [f"{t[n].step.function} {t[n].step.block} {t[n].step.op}" if len(t) > n else "koniec śladu" for t in (left, right)]
        return Difference(n + 1, "długość śladu", *rest)
    return None


# Zapis


def dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def write_jsonl(setup, trace, reason):
    """Pierwszy wiersz zawiera dane przebiegu, kolejne po jednej instrukcji, ostatni powód zakończenia."""
    rows = [dict(format=FORMAT, version=VERSION, **asdict(setup))]
    rows += [dict(**asdict(e.step), q=e.q, bodies=e.bodies) for e in trace]
    rows.append(dict(end=reason))
    return "\n".join(map(dump, rows)) + "\n"


def read_jsonl(raw):
    """Zwraca dane przebiegu, ślad i powód zakończenia. Uszkodzony plik daje ValueError."""
    if len(raw) > MAX_FILE:
        raise ValueError("Plik przebiegu przekracza 64 MB")
    try:
        lines = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if len(lines) < 2:
            raise ValueError("Niepełny zapis przebiegu")
        head, *rows, end = lines
        if head.pop("format") != FORMAT or head.pop("version") != VERSION:
            raise ValueError("Wymagany zapis przebiegu w wersji 1")
        if len(rows) > MAX_STEPS or set(end) != {"end"} or not isinstance(end["end"], str):
            raise ValueError("Niepełny zapis przebiegu")
        setup = Setup(**head)
        to_data(from_data(setup.program))
        Noisy(setup.sensors, setup.noise, setup.seed)
        numbers(setup.start, 6)
        for name, clip in setup.clips.items():
            if not isinstance(name, str):
                raise ValueError("Błędne nagranie")
            for q in clip:
                numbers(q, 6)
        for o in setup.objects or ():
            Obstacle(**o)
        return setup, [read_entry(row) for row in rows], end["end"]
    except (json.JSONDecodeError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise ValueError("Uszkodzony zapis przebiegu") from exc


def numbers(values, count):
    if len(values) != count or any(type(v) not in (int, float) or not isfinite(v) for v in values):
        raise ValueError("Błędna liczba w zapisie przebiegu")
    return tuple(values)


def read_entry(row):
    q, bodies = numbers(row.pop("q"), 6), tuple(numbers(b, 7) for b in row.pop("bodies"))
    step = Step(**row)
    numbers([step.index, step.block, step.depth, step.start_s, step.frames, *step.env.values()], 5 + len(step.env))
    if not all(isinstance(v, str) for v in (step.function, step.op, step.note)):
        raise ValueError("Błędny tekst w zapisie przebiegu")
    return Entry(step, q, bodies)


def write_csv(trace):
    """Tabela dla arkusza. Zmienne trafiają do jednej kolumny."""
    out = io.StringIO(newline="")
    table = csv.writer(out, delimiter=";", lineterminator="\r\n")
    count = max((len(e.bodies) for e in trace), default=0)
    heads = [f"klocek{i}_{axis}_mm" for i in range(1, count + 1) for axis in "xyz"]
    table.writerow(["nr", "podprogram", "blok", "instrukcja", "poziom", "start_s", "klatki",
                    *(f"q{i}_deg" for i in range(1, 7)), "zmienne", "uwaga", *heads])  # fmt: skip
    for e in trace:
        s = e.step
        table.writerow([
            s.index + 1, cell(s.function), s.block, s.op, s.depth, number(s.start_s), s.frames, *map(number, e.q),
            ", ".join(f"{k} = {number(v)}" for k, v in s.env.items()), cell(s.note),
            *(number(v) for b in e.bodies for v in b[:3]),
        ])  # fmt: skip
    return out.getvalue().encode("utf-8-sig")


def number(v):
    return f"{v:.6g}".replace(".", ",")


def cell(text):
    """Nazwa zaczynająca się jak formuła nie może się wykonać w arkuszu."""
    return "'" + text if text[:1] in "=+-@" and text else text


def describe(rows):
    """Położenie klocków do tabeli podglądu."""
    return [("fizyka", f"klocek {i}", f"X {x:.1f}  Y {y:.1f}  Z {z:.1f}{UNIT['długość']}")
            for i, (x, y, z, *_) in enumerate(rows, 1)]  # fmt: skip


def prepare(program, start, cfg, clips, sensors, noise=None, seed=0, objects=None):
    """Dane przebiegu z edytora. Zapisuje tylko użyte nagrania."""
    check_pose(cfg, start)
    names = {b.args["clip"] for f in program.functions.values() for b in f.blocks.values() if b.op == "Nagranie"}
    return Setup(
        to_data(program), tuple(start), {k: clips[k] for k in names if k in clips},
        {k: [list(r) for r in rows] for k, rows in sensors.tracks.items()}, dict(noise or {}), seed, objects,
    )  # fmt: skip

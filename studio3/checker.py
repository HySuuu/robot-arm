"""Wspólna kontrola kolizji planerów: pozycja, odcinek i pierwszy konflikt. Bez Qt, wymiary w mm."""

from dataclasses import asdict, dataclass
from functools import lru_cache
import math
from weakref import WeakMethod

import numpy as np

from host import stand
from host.config.fitting import grip_rate
from host.simulation.assembly import assembly, contacts, overlap
from host.simulation.clearance import Scene
from host.simulation.collision import box_contacts
from host.simulation.pairs import group
from host.simulation.wires import SLACK, capsules, wire_gap, wire_hits

from .mechanics import inspect_pose

# Najdłuższe przemieszczenie dowolnego punktu między próbkami.
STEP_MM = 12.0
# Największa zmiana osi między próbkami: z przeszkodami i bez nich.
STEP_DEG = 0.5, 1.5
# Przy małym odstępie odcinek jest dzielony do tego przemieszczenia.
FINE_MM = 2.0
# Większy odstęp nie skraca już obliczeń, więc dalszych par nie mierzymy.
FAR_MM = 60.0
JAWS = "szczeka_przednia", "szczeka_tylna"
PADS = "stopka_A", "stopka_B"  # chwytak adaptacyjny


@dataclass(frozen=True)
class Conflict:
    """Pierwszy konflikt na trasie. time to czas ruchu w s, index to numer próbki od 0."""

    first: str
    second: str
    q: tuple
    index: int = 0
    time: float | None = None

    @property
    def pair(self):
        return self.first, self.second

    def text(self):
        when = f" po {self.time:.2f} s" if self.time is not None else ""
        return f"Kolizja{when} • {self.first} / {self.second}"

    def report(self):
        return asdict(self)


class CollisionError(ValueError):
    """Trasa odrzucona. samples to (kąty, czas, ładunek) od początku ruchu do konfliktu włącznie."""

    def __init__(self, text, conflict=None, samples=(), objects=()):
        super().__init__(text)
        self.conflict = conflict
        self.samples = list(samples)
        self.objects = list(objects)


@dataclass(frozen=True, eq=False)
class Load:
    """Klocek w szczękach albo odłożony. Trzymany zachowuje położenie względem TCP."""

    center: np.ndarray
    axes: np.ndarray
    half: np.ndarray
    held: bool = False

    @classmethod
    def grasp(cls, box, parts, tip):
        center, axes, half = box
        frame = parts.frames[2]
        return cls(frame.T @ (center - tip), frame.T @ axes, np.asarray(half, float), True)

    @classmethod
    def rest(cls, box):
        center, axes, half = box
        return cls(np.array(center, float), np.array(axes, float), np.asarray(half, float))

    def at(self, parts, tip):
        if not self.held:
            return self.center, self.axes, self.half
        frame = parts.frames[2]
        return tip + frame @ self.center, frame @ self.axes, self.half


@lru_cache(maxsize=4)
def reach(cfg):
    """Największa odległość punktu narzędzia od osi nadgarstka i od osi obrotu chwytaka."""
    far = side = 0.0
    for grip in (cfg.joints[5].min_deg, 90, cfg.joints[5].max_deg):
        parts, _, _ = assembly([90, 90, 90, 90, 90, grip], cfg)
        wrist, frame = parts.frames[1][2][0], parts.frames[2]
        names = [n for n in parts if group(n) == 5]
        points = (np.concatenate([parts[n].reshape(-1, 3) for n in names]) - wrist) @ frame
        far = max(far, float(np.linalg.norm(points, axis=1).max()))
        side = max(side, float(np.linalg.norm(points[:, 1:], axis=1).max()))
    return far, side


def remember(method, size):
    """Pamięć wyników metody, która nie trzyma jej właściciela.

    Zwykłe lru_cache tworzy pętlę odwołań. Obiekt z siatkami STL zostaje wtedy w pamięci, aż Python
    sprawdzi najstarsze obiekty, a to przy długiej pracy zdarza się rzadko.
    """
    weak = WeakMethod(method)
    return lru_cache(maxsize=size)(lambda *args: weak()(*args))


class CollisionChecker:
    """Te same zasady dla ruchu, wieży, sortowania i odtwarzania.

    pose() sprawdza pozycję, link() ruch między dwiema wolnymi pozycjami. Gdy odstęp na końcach
    odcinka jest większy niż możliwe przemieszczenie, siatki ramienia, ładunek i przewody nie
    mogą się zetknąć po drodze. W przeciwnym razie odcinek jest dzielony.
    """

    def __init__(self, cfg, boxes=(), *, cancelled=lambda: False, tooling=True, slack=SLACK):
        if slack < 0:
            raise ValueError("Zapas przewodów nie może być ujemny")
        self.cfg = cfg
        self.boxes = list(boxes)
        self.cancelled = cancelled
        self.tooling = tooling
        self.slack = slack
        self.far, self.side = reach(cfg)
        self.jaws = JAWS if cfg.tool.kind == "jenga" else PADS
        self.grip = grip_rate(cfg)
        self.checked = 0
        self.known = None  # ostatni pomiar odstępu: pozycja, ładunek, odstęp i promień
        self.build = remember(self.assemble, 16)

    def assemble(self, q):
        parts, tip, _ = assembly(q, self.cfg)
        return parts, tip, capsules(parts.frames) if self.tooling else None

    def pose(self, q, load=None):
        """Para w kolizji albo None."""
        if self.cancelled():
            raise InterruptedError("Anulowano")
        self.checked += 1
        if len(q) != 6:
            return "pozycja", "liczba osi"
        for i, (v, joint) in enumerate(zip(q, self.cfg.joints), 1):
            if not joint.min_deg <= v <= joint.max_deg:
                return f"oś {i}", "limit"
        parts, tip, wires = self.build(tuple(q))
        if load is not None:
            box = load.at(parts, tip)
            if box[0][2] - np.abs(box[1][2]) @ box[2] < -0.05:
                return "klocek", "stol"
            if overlap(box, stand.BOX):
                return "klocek", stand.NAME
            for i, other in enumerate(self.boxes, 1):
                if overlap(box, other):
                    return "klocek", f"Obiekt {i}"
        if found := contacts(parts):
            return found[0]
        if load is not None:
            # Nominalna szczelina szczęk nie obejmuje okładzin, stąd pads.
            if found := box_contacts(parts, box, "klocek", pads=True):
                return found[0]
            if self.tooling and (found := wire_hits(wires, [box])):
                return found[0][0], "klocek"
        if not self.boxes:
            return None
        if self.tooling:
            # Bez zapasu wystarczą siatki przewodów. Zapas wymaga przestrzeni z kapsuł.
            found = wire_hits(wires, self.boxes, self.slack) if self.slack else []
            if found := found or inspect_pose(parts, self.boxes, wires=not self.slack):
                return found[0][0], f"Obiekt {found[0][1]}"
        for i, box in enumerate(self.boxes, 1):
            # Solid oriented boxes enclose the pads even when the obstacle
            # is fully embedded in a mesh or lies between its triangles.
            for key in self.jaws:
                if overlap(parts.bounds[key], box):
                    return key, f"Obiekt {i}"
            if found := box_contacts(parts, box, f"Obiekt {i}"):
                return found[0]
        return None

    def clearance(self, q, load=None):
        """Najmniejszy odstęp w kontrolowanych parach i promień ramienia od osi podstawy."""
        parts, tip, wires = self.build(tuple(q))
        scene = Scene(parts, self.boxes)
        found = [FAR_MM]
        if gap := scene.nearest(limit=FAR_MM):
            found.append(gap.mm)
        found.append(scene.table().mm)
        scene.box(stand.NAME, stand.BOX)
        if gap := scene.nearest([(n, stand.NAME) for n in scene.parts if group(n) > 0], limit=min(found)):
            found.append(gap.mm)
        radius = max(
            float(np.hypot(*np.maximum(np.abs(scene.low[n]), np.abs(scene.high[n]))[:2])) for n in scene.parts
        )
        if load is not None:
            box = load.at(parts, tip)
            scene.box("Klocek", box)
            pairs = [("Klocek", f"Obiekt {i}") for i in range(1, len(self.boxes) + 1)]
            pairs.append(("Klocek", stand.NAME))
            if not load.held:
                pairs += [(n, "Klocek") for n in scene.parts]
            else:
                # Klocek w szczękach może wystawać dalej niż ramię.
                radius = max(radius, float(np.hypot(*box[0][:2]) + np.linalg.norm(box[2])))
            if pairs and (gap := scene.nearest(pairs, limit=min(found))):
                found.append(gap.mm)
        if self.tooling and (self.boxes or load is not None):
            spaces = [(box, self.slack) for box in self.boxes]
            if load is not None:
                spaces.append((load.at(parts, tip), 0.0))
            for box, slack in spaces:
                found.append(max(0.0, wire_gap(wires, box, min(found) + slack) - slack))
        return min(found), radius

    def release(self, rows, load):
        """Najmniejszy odstęp ramienia od leżącego klocka."""
        found = []
        for q in rows:
            parts, tip, _ = self.build(tuple(q))
            scene = Scene(parts)
            scene.box("Klocek", load.at(parts, tip))
            if gap := scene.nearest([(n, "Klocek") for n in scene.parts]):
                found.append(gap.mm)
        return min(found, default=None)

    def travel(self, a, b, radius=None, load=None):
        """Górne ograniczenie przemieszczenia dowolnego punktu przy ruchu prostym w kątach."""
        k = self.cfg.kinematics
        far, side = self.far, self.side
        if load is not None and load.held:
            size = float(np.linalg.norm(load.half))
            lateral = float(np.linalg.norm(load.center[1:])) + size
            far = max(far, math.hypot(k.l_tool_mm + abs(float(load.center[0])) + size, lateral))
            side = max(side, lateral)
        base, shoulder, elbow, wrist, roll, grip = np.radians(np.abs(np.subtract(b, a)))
        inner = shoulder * (k.l1_mm + k.l2_mm + far) + elbow * (k.l2_mm + far) + wrist * far
        inner += roll * side + math.degrees(grip) * self.grip
        if radius is None:
            radius = k.l1_mm + k.l2_mm + far
        return float(inner + base * (radius + inner))

    def steps(self, a, b):
        """Liczba próbek rośnie ze zmianą kąta i z przemieszczeniem ramienia."""
        angle = float(np.max(np.abs(np.subtract(a, b)))) / STEP_DEG[not self.boxes]
        return max(1, math.ceil(angle), math.ceil(self.travel(a, b) / STEP_MM))

    def covered(self, a, b, load):
        """Czy ostatni zmierzony odstęp wystarcza na dojście do a i ruch do b."""
        if self.known is None or self.known[1] is not load:
            return False
        q, _, distance, radius = self.known
        return self.travel(q, a, radius, load) + self.travel(a, b, radius + distance, load) < distance

    def measure(self, q, load):
        if self.known is None or self.known[1] is not load or tuple(self.known[0]) != tuple(q):
            self.known = np.array(q, float), load, *self.clearance(q, load)
        return self.known[2:]

    def link(self, a, b, load=None):
        """Konflikt między wolnymi pozycjami a i b: (ułamek odcinka, kąty, para) albo None."""
        return self.split(np.asarray(a, float), np.asarray(b, float), 0.0, 1.0, load)

    def split(self, p, q, low, high, load):
        """Część odcinka od low do high. Osobna metoda, bo rekurencja w funkcji wewnętrznej trzyma kontroler w pamięci."""
        # Najpierw tanie ograniczenia, bez mierzenia odstępu.
        if self.travel(p, q, load=load) <= FINE_MM or self.covered(p, q, load):
            return None
        first, radius = self.measure(p, load)
        distance = self.travel(p, q, radius, load)
        if distance <= FINE_MM or distance < first:
            return None
        second, _ = self.measure(q, load)
        if distance < first + second:
            return None
        middle, at = (p + q) / 2, (low + high) / 2
        if pair := self.pose(middle, load):
            return at, middle, pair
        return self.split(p, middle, low, at, load) or self.split(middle, q, at, high, load)


class Track:
    """Kontrola trasy próbka po próbce. Zatrzymuje się na pierwszym konflikcie."""

    def __init__(self, checker, start=0.0):
        self.checker = checker
        self.samples = []  # (kąty, czas, ładunek) od początku trasy
        self.last = None
        self.clock = start
        self.item = None
        self.conflict = None

    def load(self, box, held, q):
        """Ten sam obiekt ładunku, dopóki klocek leży w miejscu albo jest trzymany."""
        item = self.item
        if box is None:
            self.item = None
        elif item is None or item.held != held:
            parts, tip, _ = self.checker.build(tuple(q))
            self.item = Load.grasp(box, parts, tip) if held else Load.rest(box)
        elif not held and not (np.allclose(item.center, box[0]) and np.allclose(item.axes, box[1])):
            self.item = Load.rest(box)
        return self.item

    def feed(self, q, seconds, load=None):
        """Dodaje próbkę osiągniętą po czasie seconds od poprzedniej. Zwraca konflikt albo None."""
        clock = self.clock + (seconds if self.last is not None else 0.0)
        found = None
        if self.last is not None:
            before, previous = self.last
            # Przy zmianie stanu klocka odcinek sprawdzamy z jego wcześniejszym położeniem.
            found = self.checker.link(before, q, previous)
        if found:
            at, q, pair = found
            clock -= seconds * (1 - at)
        else:
            pair = self.checker.pose(q, load)
        self.samples.append((list(map(float, q)), clock, load if not found else previous))
        self.last, self.clock = (q, load), clock
        if pair:
            self.conflict = Conflict(*pair, tuple(map(float, q)), len(self.samples) - 1, clock)
        return self.conflict

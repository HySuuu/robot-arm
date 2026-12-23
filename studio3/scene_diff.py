"""Porównanie dwóch obserwacji klocków: co się zmieniło i czy stary plan nadal pasuje."""

from dataclasses import asdict, dataclass, field
from enum import Enum

import cv2
import numpy as np

from host.simulation.stability import footprint
from host.simulation.workbench import record
from host.stand import MAT
from host.vision.platform import TOP

from .tolerance import Jaws
from .watch import angle_delta, distance, same

REACH_MM = 20  # dalej to już zniknięcie i nowy klocek
CLEAR_MM = 5  # o tyle najlepsze przypisanie musi być lepsze od następnego
DELTA = 48  # próg zmiany koloru, jak w evidence.obstructed


class Change(Enum):
    SAME = "bez zmian"
    MOVED = "przesunięty"
    MISSING = "zabrany"
    HIDDEN = "niewidoczny"
    NEW = "nowy"
    AMBIGUOUS = "niejednoznaczny"


@dataclass(frozen=True)
class Item:
    change: Change
    before: int | None = None
    after: int | None = None
    shift_mm: float | None = None
    turn_deg: float | None = None
    note: str = ""

    def __str__(self):
        name = f"ID {self.after if self.before is None else self.before}"
        return f"{name}: {self.change.value}" + (f", {self.note}" if self.note else "")


@dataclass(frozen=True)
class SceneDiff:
    items: list
    before: list = field(repr=False, default_factory=list)
    after: list = field(repr=False, default_factory=list)

    @property
    def same(self):
        return all(i.change is Change.SAME for i in self.items)

    @property
    def blocked(self):
        """Nie wiadomo, co jest na stole. Nowy plan z takiej obserwacji pominąłby klocek."""
        return any(i.change in (Change.HIDDEN, Change.AMBIGUOUS) for i in self.items)

    @property
    def renumbered(self):
        """Numer z nowej obserwacji dla każdego rozpoznanego klocka."""
        return {i.before: i.after for i in self.items if i.before is not None and i.after is not None}

    def __str__(self):
        return " • ".join(str(i) for i in self.items if i.change is not Change.SAME) or "Bez zmian"

    def report(self):
        def scene(tracks):
            return [dict(id=key, **record(obj)) for key, obj in tracks]

        return dict(
            version=1,
            same=self.same,
            blocked=self.blocked,
            changes=[{**asdict(i), "change": i.change.value} for i in self.items],
            before=scene(self.before),
            after=scene(self.after),
        )


def matchings(options, used=frozenset()):
    """Wszystkie przypisania. options: lista [(indeks po, koszt), ...] dla kolejnych klocków."""
    if not options:
        yield (), 0, 0.0
        return
    for j, cost in options[0]:
        if j not in used:
            for rest, count, total in matchings(options[1:], used | {j}):
                yield (j, *rest), count + 1, total + cost
    for rest, count, total in matchings(options[1:], used):
        yield (None, *rest), count, total


def assign(before, after):
    """Najlepsze przypisanie według położenia, nie numeru. Drugi wynik: klocki bez pewnej pary."""
    options = [
        [(j, distance(a, b)) for j, (_, b) in enumerate(after) if same(a, b) and distance(a, b) <= REACH_MM]
        for _, a in before
    ]
    found = sorted(matchings(options), key=lambda m: (-m[1], m[2]))
    best = found[0]
    unsure = set()
    for other in found[1:]:
        if other[1] < best[1] or other[2] - best[2] >= CLEAR_MM:
            break
        unsure |= {i for i, (a, b) in enumerate(zip(best[0], other[0])) if a != b}
    return best[0], unsure


def pixels(obj, shape):
    left, top = MAT if shape[1] == 480 else (0, TOP)  # mała mata albo cała platforma
    points = (footprint(obj) - [left, top]) * [2, -2]
    return np.rint(points).astype(np.int32)


def emptied(obj, before, after, visible):
    """Czy w miejscu klocka widać podłoże. Zasłonięcie i zgubiony kontur dają False."""
    if before is None or after is None or before.shape != after.shape:
        return False
    place = np.zeros(before.shape[:2], np.uint8)
    cv2.fillConvexPoly(place, pixels(obj, before.shape), 255)
    around = cv2.dilate(place, np.ones((25, 25), np.uint8)) & ~cv2.dilate(place, np.ones((7, 7), np.uint8))
    inside = cv2.erode(place, np.ones((5, 5), np.uint8))
    for other in visible:
        mask = np.zeros_like(place)
        cv2.fillConvexPoly(mask, pixels(other, before.shape), 255)
        mask = ~cv2.dilate(mask, np.ones((9, 9), np.uint8))
        around &= mask
        inside &= mask
    if min(np.count_nonzero(around), np.count_nonzero(inside)) < 200:
        return False
    delta = cv2.absdiff(before, after).max(axis=2) > DELTA
    ground = np.median(after[around > 0], axis=0)
    bare = np.abs(after[inside > 0].astype(int) - ground).max(axis=1) <= DELTA / 2
    # Otoczenie bez zmian, a prawie całe wnętrze zmieniło się w podłoże.
    return delta[around > 0].mean() < 0.05 and delta[inside > 0].mean() > 0.9 and bare.mean() > 0.9


def compare(before, after, mat_before=None, mat_after=None, jaws=None):
    jaws = jaws or Jaws()
    pairs, unsure = assign(before, after)
    items = []
    visible = [obj for _, obj in after]
    for i, (key, old) in enumerate(before):
        j = pairs[i]
        if i in unsure:
            items.append(Item(Change.AMBIGUOUS, key, note="kilka możliwych położeń"))
        elif j is None:
            gone = emptied(old, mat_before, mat_after, visible)
            items.append(
                Item(Change.MISSING, key, note="widać puste miejsce")
                if gone
                else Item(Change.HIDDEN, key, note="zasłonięty albo zgubiony przez detektor")
            )
        else:
            number, new = after[j]
            turn = angle_delta(old, new)
            reason = jaws.check(new.x - old.x, new.y - old.y, old.yaw, turn)
            renamed = f"nowy numer {number}" if number != key else ""
            items.append(
                Item(
                    Change.MOVED if reason else Change.SAME,
                    key,
                    number,
                    distance(old, new),
                    turn,
                    ", ".join(filter(None, (reason, renamed))),
                )
            )
    # Przy niepewnym przypisaniu nie wiadomo, który z klocków jest nowy.
    items += [
        Item(Change.NEW, after=number)
        for j, (number, _) in enumerate(after)
        if j not in pairs and not unsure
    ]
    return SceneDiff(items, list(before), list(after))

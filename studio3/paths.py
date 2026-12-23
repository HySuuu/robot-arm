"""Odcinki i łuki TCP, ich czas, płynne naroża i kontrola dokładności. Bez Qt, wymiary w mm."""

from dataclasses import dataclass, field
import math

import numpy as np

from host.simulation.scene import geometry

from .laws import BUILD
from .ranking import jumps
from .trajectory import limits, slowdown

STEP = 0.04  # s, odstęp próbek odtwarzania
FINEST = 0.01  # s, krok pętli sterownika
MAX_SAMPLES = 6000


def circle(a, b, c):
    """Łuk od a przez c do b: środek, dwa promienie i kąt."""
    a, b, c = (np.asarray(p, float) for p in (a, b, c))
    u, v = c - a, b - a
    n = np.cross(u, v)
    size = np.linalg.norm(n)
    if size < 1e-6 or size < 1e-4 * np.linalg.norm(u) * np.linalg.norm(v):
        raise ValueError("Punkty współliniowe")
    n /= size
    center = a + np.linalg.solve([u, v, n], [u @ u / 2, v @ v / 2, 0])
    x = a - center
    y = np.cross(n, x)
    return center, x, y, float(np.arctan2((b - center) @ y, (b - center) @ x) % (2 * np.pi))


class Line:
    def __init__(self, a, b):
        self.a, self.b = np.asarray(a, float), np.asarray(b, float)
        self.length = float(np.linalg.norm(self.b - self.a))

    def at(self, s):
        return self.a + np.asarray(s)[:, None] / (self.length or 1) * (self.b - self.a)


class Arc:
    def __init__(self, a, b, through):
        self.center, self.x, self.y, self.angle = circle(a, b, through)
        self.radius = float(np.linalg.norm(self.x))
        self.length = self.radius * self.angle

    def at(self, s):
        t = np.asarray(s)[:, None] / self.radius
        return self.center + np.cos(t) * self.x + np.sin(t) * self.y


def polyline(points):
    """Kolejne odcinki przez podane punkty."""
    p = np.asarray(points, float)
    if p.ndim != 2 or p.shape[1:] != (3,) or not 2 <= len(p) <= 50 or not np.isfinite(p).all():
        raise ValueError("Podaj 2–50 punktów XYZ")
    if np.linalg.norm(np.diff(p, axis=0), axis=1).min() < 0.1:
        raise ValueError("Sąsiednie punkty muszą się różnić o co najmniej 0,1 mm")
    return [Line(a, b) for a, b in zip(p, p[1:])]


def deviation(points, reference):
    """Odległość każdego punktu od łamanej reference."""
    p, r = np.asarray(points, float), np.asarray(reference, float)
    a, d = r[:-1], np.diff(r, axis=0)
    square = np.maximum((d**2).sum(1), 1e-18)
    best = np.full(len(p), np.inf)
    for start, way, size in zip(a, d, square):
        t = np.clip((p - start) @ way / size, 0, 1)
        best = np.minimum(best, np.linalg.norm(p - start - t[:, None] * way, axis=1))
    return best


@dataclass
class Motion:
    """Próbki ruchu w stałych odstępach dt, od postoju do postoju."""

    q: np.ndarray
    dt: float
    law: str
    path_error: float  # największa odchyłka TCP od toru, także między próbkami [mm]
    corner_error: float  # największe oddalenie toru od zadanych odcinków przy narożach [mm]
    xyz: np.ndarray
    cfg: object = field(repr=False)

    @property
    def duration(self):
        return (len(self.q) - 1) * self.dt

    @property
    def times(self):
        return np.arange(len(self.q)) * self.dt

    @property
    def usage(self):
        """Największe wykorzystanie limitów prędkości, przyspieszenia i szarpnięcia dla każdej osi."""
        values = np.pad(self.q, ((3, 3), (0, 0)), mode="edge")
        result = []
        for bound in limits(self.cfg):
            values = np.diff(values, axis=0) / self.dt
            result.append(np.abs(values).max(0) / bound)
        return np.array(result)

    @property
    def jerk(self):
        """Szarpnięcie osi [°/s³] z różnic trzeciego rzędu."""
        return np.diff(np.pad(self.q, ((2, 1), (0, 0)), mode="edge"), 3, axis=0) / self.dt**3

    def summary(self):
        speed, accel, jerk = self.usage.max(1)
        return dict(
            profil=self.law,
            czas_s=self.duration,
            blad_toru_mm=self.path_error,
            naroze_mm=self.corner_error,
            predkosc_proc=100 * float(speed),
            przyspieszenie_proc=100 * float(accel),
            szarpniecie_proc=100 * float(jerk),
            szarpniecie_deg_s3=float(np.abs(self.jerk).max()),
        )


def tips(rows, cfg):
    return np.array([geometry(list(q), cfg)[0][-1] for q in rows])


def trace(piece):
    """Punkty do pomiaru odchyłki. Cięciwa łuku różni się od niego o mniej niż 0,01 mm."""
    return piece.at(np.linspace(0, piece.length, 2 if isinstance(piece, Line) else 721))


class Timeline:
    """Przejazdy po kolejnych odcinkach. Zakładka rozpoczyna następny, zanim poprzedni się skończy."""

    def __init__(self, pieces, laws, stretches):
        self.pieces, self.laws = pieces, laws
        self.stretches = np.array(stretches, float)
        self.times = np.array([law.duration for law in laws]) * self.stretches
        self.overlaps = np.zeros(len(pieces) - 1)

    @property
    def starts(self):
        return np.r_[0, np.cumsum(self.times[:-1] - self.overlaps)]

    @property
    def duration(self):
        return float(self.starts[-1] + self.times[-1])

    def at(self, times):
        result = np.tile(self.pieces[0].at([0.0]), (len(times), 1))
        for piece, law, stretch, start in zip(self.pieces, self.laws, self.stretches, self.starts):
            result += piece.at(law((times - start) / stretch)) - piece.at([0.0])
        return result

    def error(self, i):
        """Oddalenie od zadanego toru w zakładce i. Tor między próbkami jest prawie prosty."""
        begin = self.starts[i + 1]
        points = self.at(np.linspace(begin, begin + self.overlaps[i], 161))
        return float(np.minimum(*(deviation(points, trace(p)) for p in self.pieces[i : i + 2])).max())

    def blend(self, tolerance):
        """Najdłuższe zakładki, przy których tor mieści się w tolerancji naroża."""
        for i in range(len(self.overlaps)):
            # Połowa krótszego przejazdu, więc zakładki nie nachodzą na siebie.
            low, high = 0.0, float(min(self.times[i : i + 2])) / 2
            self.overlaps[i] = high
            if self.error(i) > tolerance:
                for _ in range(24):
                    self.overlaps[i] = middle = (low + high) / 2
                    low, high = (middle, high) if self.error(i) <= tolerance else (low, middle)
                self.overlaps[i] = low


def sample(timeline, solve, cfg, step, scale=1.0):
    """Kąty w stałych odstępach. Wydłuża ruch, aż wszystkie osie mieszczą się w limitach."""
    total = timeline.duration
    for _ in range(12):
        count = max(1, math.ceil(total * scale / step - 1e-9))
        if count > MAX_SAMPLES:
            raise ValueError("Ruch trwałby zbyt długo. Skróć trasę albo odsuń ją od osi podstawy")
        q = np.array([solve(p) for p in timeline.at(np.linspace(0, total, count + 1))])
        excess = slowdown(q, np.full(count + 1, step), cfg)
        if excess <= 1 + 1e-9:
            return q, count * step / total
        scale = count * step / total * excess * 1.002
    raise ValueError("Nie udało się dobrać czasu do limitów osi")


def shortest(timeline, solve, cfg, step, corner):
    """Najkrótszy ruch z tych, które mieszczą się w tolerancji naroża.

    Długa zakładka przy ostrym narożu dodaje przyspieszenia obu odcinków i bywa wolniejsza niż krótka,
    dlatego sprawdzane są też krótsze i postój.
    """
    best = sample(timeline, solve, cfg, step)[0], 0.0
    if corner and len(timeline.pieces) > 1:
        timeline.blend(corner)
        longest, chosen = timeline.overlaps, np.zeros_like(timeline.overlaps)
        for share in (0.25, 0.5, 0.75, 1.0):
            timeline.overlaps = longest * share
            q = sample(timeline, solve, cfg, step)[0]
            if len(q) <= len(best[0]):
                best = q, max(timeline.error(i) for i in range(len(longest)))
                chosen = timeline.overlaps
        timeline.overlaps = chosen
    return best


def timing(piece, solve, cfg, law, step):
    """Profil czasu jednego odcinka i jego wydłużenie do limitów osi."""
    grid = np.linspace(0, piece.length, max(40, math.ceil(piece.length / 2)) + 1)
    rows = np.array([solve(p) for p in piece.at(grid)])
    if found := jumps(rows, cfg):
        raise ValueError(str(found[0]))
    slope = np.abs(np.gradient(rows, grid, axis=0)).max(0)
    moving = slope > 1e-9
    profile = BUILD[law](piece.length, *(float(np.min(b[moving] / slope[moving])) for b in limits(cfg)))
    return profile, sample(Timeline([piece], [profile], [1.0]), solve, cfg, step)[1]


def move(pieces, solve, cfg, *, law="s-curve", corner=0.0, tolerance=0.5):
    """Ruch od postoju do postoju. solve zamienia punkt TCP na sześć kątów.

    corner: dopuszczalne oddalenie od naroża [mm]. Zero oznacza postój w każdym narożu.
    tolerance: dopuszczalna odchyłka TCP między próbkami [mm]. W razie potrzeby próbki są gęstsze.
    """
    if law not in BUILD:
        raise ValueError("Nieznany profil ruchu")
    if not math.isfinite(tolerance) or not 0.05 <= tolerance <= 20:
        raise ValueError("Tolerancja toru 0,05–20 mm")
    if not math.isfinite(corner) or not 0 <= corner <= 100:
        raise ValueError("Tolerancja naroża 0–100 mm")
    step = STEP
    while True:
        timeline = Timeline(pieces, *zip(*(timing(p, solve, cfg, law, step) for p in pieces)))
        q, away = shortest(timeline, solve, cfg, step, corner)
        # Między próbkami osie poruszają się prosto w kątach, więc TCP zbacza najbardziej w połowie.
        between = tips((q[:-1] + q[1:]) / 2, cfg)
        clock = np.linspace(0, timeline.duration, 8 * (len(q) - 1) + 1)
        curve = np.concatenate([trace(p) for p in pieces]) if not away else timeline.at(clock)
        worst = float(deviation(between, curve).max())
        if worst <= tolerance:
            return Motion(q, step, law, worst, away, tips(q, cfg), cfg)
        if step <= FINEST:
            raise ValueError(f"TCP zbacza o {worst:.2f} mm. Zwiększ tolerancję toru")
        step = max(FINEST, step / 2)

"""Profile czasowe ruchu od postoju do postoju: S-curve i wielomian piątego stopnia. Bez Qt."""

import math

import numpy as np

LAWS = {
    "s-curve": "S-curve, limit szarpnięcia",
    "kwintyczny": "Wielomian piątego stopnia",
}


def valid(distance, limits):
    if not math.isfinite(distance) or distance < 0 or not all(math.isfinite(v) and v > 0 for v in limits):
        raise ValueError("Droga nie może być ujemna, a limity muszą być dodatnie")


class SCurve:
    """Siedem faz stałego szarpnięcia. Najkrótszy ruch w limitach prędkości, przyspieszenia i szarpnięcia."""

    def __init__(self, distance, speed, accel, jerk):
        valid(distance, (speed, accel, jerk))
        self.distance = distance
        # Czas narastania przyspieszenia i czas całego rozpędzania.
        rise = accel / jerk if speed * jerk >= accel**2 else math.sqrt(speed / jerk)
        ramp = rise + speed / (jerk * rise)
        cruise = distance / speed - ramp
        if cruise < 0:
            # Droga jest za krótka na pełną prędkość.
            cruise = 0.0
            rise = min(accel / jerk, math.cbrt(distance / (2 * jerk)))
            ramp = rise / 2 + math.sqrt(rise**2 / 4 + distance / (jerk * rise)) if rise else 0.0
        hold = max(0.0, ramp - 2 * rise)
        self.steps = np.array([rise, hold, rise, cruise, rise, hold, rise])
        self.jerks = np.array([1, 0, -1, 0, -1, 0, 1]) * jerk
        self.edges = np.r_[0, np.cumsum(self.steps)]
        self.duration = float(self.edges[-1])
        self.states = [(0.0, 0.0, 0.0)]
        for t, j in zip(self.steps, self.jerks):
            self.states.append(self.advance(self.states[-1], j, t))

    @staticmethod
    def advance(state, j, t):
        s, v, a = state
        return s + t * (v + t * (a / 2 + t * j / 6)), v + t * (a + t * j / 2), a + t * j

    def __call__(self, times):
        """Droga w podanych chwilach."""
        times = np.clip(np.asarray(times, float), 0, self.duration)
        phase = np.clip(np.searchsorted(self.edges, times, side="right") - 1, 0, 6)
        start = np.array(self.states)[phase]
        s = self.advance(start.T, self.jerks[phase], times - self.edges[phase])[0]
        return np.where(times >= self.duration, self.distance, np.clip(s, 0, self.distance))


class Quintic:
    """10u³ − 15u⁴ + 6u⁵. Maksima pochodnych: 15/8, 10/√3 i 60."""

    def __init__(self, distance, speed, accel, jerk):
        valid(distance, (speed, accel, jerk))
        self.distance = distance
        self.duration = max(
            1.875 * distance / speed,
            math.sqrt(10 / math.sqrt(3) * distance / accel),
            math.cbrt(60 * distance / jerk),
        )

    def __call__(self, times):
        u = np.clip(np.asarray(times, float) / self.duration, 0, 1) if self.duration else np.ones(np.shape(times))
        return self.distance * u**3 * (10 + u * (-15 + 6 * u))


BUILD = {"s-curve": SCurve, "kwintyczny": Quintic}


def joint_law(delta, bounds, law="s-curve"):
    """Wspólny postęp 0–1 dla wszystkich osi, więc każda kończy w tej samej chwili.

    Zwraca profil i numer osi, która wyznacza czas (najwolniejsza oś, licząc od 0).
    """
    d = np.abs(np.asarray(delta, float))
    if not np.isfinite(d).all():
        raise ValueError("Niepoprawna zmiana kątów")
    moving = d > 1e-12
    if not moving.any():
        return BUILD[law](0.0, 1.0, 1.0, 1.0), 0
    alone = [BUILD[law](d[i], *(b[i] for b in bounds)).duration if moving[i] else 0.0 for i in range(len(d))]
    tight = [float(np.min(b[moving] / d[moving])) for b in map(np.asarray, bounds)]
    return BUILD[law](1.0, *tight), int(np.argmax(alone))

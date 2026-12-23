"""Reakcja serwa: opóźnienie, człon pierwszego rzędu i martwa strefa. Kąty w stopniach, czas w s."""

from collections import deque
from dataclasses import dataclass, replace
import math

import numpy as np


@dataclass(frozen=True)
class Response:
    """Zera oznaczają idealne serwo. Parametry wymagają pomiaru na konkretnej osi."""

    delay_s: float = 0.0  # czas od polecenia do początku reakcji
    lag_s: float = 0.0  # stała czasowa: po niej zostaje 37% drogi
    deadband_deg: float = 0.0  # całkowita szerokość strefy bez reakcji
    speed_deg_s: float = math.inf

    def __post_init__(self):
        if not (0 <= self.delay_s <= 2 and 0 <= self.lag_s <= 5 and 0 <= self.deadband_deg <= 30):
            raise ValueError("Opóźnienie 0–2 s, stała czasowa 0–5 s, martwa strefa 0–30°")
        if not self.speed_deg_s > 0:
            raise ValueError("Prędkość musi być dodatnia")


class Servo:
    """Stan jednej lub wielu osi o tych samych parametrach."""

    def __init__(self, response, start):
        self.response = response
        self.position = np.array(start, float)
        self.clock = 0.0
        self.current = self.position.copy()  # polecenie, które dotarło do serwa
        self.queue = deque()

    def step(self, command, dt):
        r = self.response
        command = np.array(command, float)
        if not np.isfinite(command).all():
            raise ValueError("Niepoprawne polecenie serwa")
        self.queue.append((self.clock, command))
        while self.queue and self.queue[0][0] <= self.clock - r.delay_s + 1e-9:
            self.current = self.queue.popleft()[1]
        self.clock += dt
        error = self.current - self.position
        # Serwo zatrzymuje się na brzegu strefy i nie dochodzi do środka.
        drive = np.sign(error) * np.maximum(0, np.abs(error) - r.deadband_deg / 2)
        change = drive * (1 - math.exp(-dt / r.lag_s) if r.lag_s else 1.0)
        self.position = self.position + np.clip(change, -r.speed_deg_s * dt, r.speed_deg_s * dt)
        return self.position


def respond(response, times, command):
    """Kąt serwa w podanych chwilach dla polecenia zmieniającego się skokowo."""
    times, command = np.asarray(times, float), np.asarray(command, float)
    if times.ndim != 1 or len(times) < 2 or len(command) != len(times) or not np.all(np.diff(times) > 0):
        raise ValueError("Czas musi rosnąć i mieć tyle próbek co polecenie")
    fine = max(1, math.ceil(float(np.diff(times).max()) / 0.002))
    servo = Servo(response, command[0])
    result = [servo.position]
    for wanted, dt in zip(command, np.diff(times)):
        for _ in range(fine):
            servo.step(wanted, dt / fine)
        result.append(servo.position)
    return np.array(result)


def fit(times, command, measured, speed_deg_s=math.inf):
    """Parametry reakcji z zapisu próby. Zwraca Response i błąd średniokwadratowy [°]."""
    measured = np.asarray(measured, float)
    if len(measured) != len(times) or not np.isfinite(measured).all():
        raise ValueError("Pomiar musi mieć tyle próbek co polecenie")
    if np.ptp(command) < 1:
        raise ValueError("Polecenie musi zmieniać się co najmniej o 1°")
    offset = float(measured[0] - np.asarray(command, float)[0])

    def error(r):
        return float(np.sqrt(np.mean((respond(r, times, command) + offset - measured) ** 2)))

    # Siatka, a potem przeszukiwanie wokół najlepszego punktu z malejącym krokiem.
    grid = [
        Response(d, lag, band, speed_deg_s)
        for d in (0, 0.02, 0.05, 0.1, 0.2) for lag in (0, 0.02, 0.05, 0.1, 0.25) for band in (0, 1, 3)
    ]
    best = min(grid, key=error)
    score = error(best)
    steps = dict(delay_s=0.02, lag_s=0.02, deadband_deg=0.5)
    for _ in range(60):
        improved = False
        for name, step in steps.items():
            for sign in (-1, 1):
                value = max(0.0, getattr(best, name) + sign * step)
                try:
                    trial = replace(best, **{name: value})
                except ValueError:
                    continue
                if (now := error(trial)) < score - 1e-12:
                    best, score, improved = trial, now, True
        if not improved:
            steps = {k: v / 2 for k, v in steps.items()}
            if steps["delay_s"] < 2e-4:
                break
    return best, score

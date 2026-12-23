"""Filtry kątów przegubów: EMA, One Euro lub Kalman, martwa strefa i dojazd po przerwie."""

from __future__ import annotations

from collections import deque
from collections.abc import Collection, Sequence
import math

import numpy as np

from host.config import AppConfig, FilterConfig

STEP_S = 1 / 30  # odstęp klatek, gdy źródło nie podaje czasu


class EMAFilter:
    """Wykładnicza średnia krocząca (Exponential Moving Average) dla wektora kątów."""

    def __init__(self, alpha: float = 0.3) -> None:
        if not (0.0 < alpha <= 1.0):
            raise ValueError(f"alpha musi należeć do (0, 1], otrzymano {alpha}.")
        self.alpha = float(alpha)
        self._state: list[float] | None = None

    def reset(self) -> None:
        self._state = None

    def update(self, values: Sequence[float]) -> list[float]:
        vals = [float(v) for v in values]
        if self._state is None:
            self._state = list(vals)
            return list(self._state)
        if len(vals) != len(self._state):
            raise ValueError(
                f"Niezgodna liczba kanałów: oczekiwano {len(self._state)}, otrzymano {len(vals)}."
            )
        a = self.alpha
        one_minus_a = 1.0 - a
        self._state = [a * v + one_minus_a * prev for v, prev in zip(vals, self._state)]
        return list(self._state)


class DeadbandFilter:
    """Martwa strefa (deadband) tłumiąca drobne drgania wokół bieżącej pozycji."""

    def __init__(self, deadband: float = 1.0) -> None:
        if deadband < 0.0:
            raise ValueError(f"deadband nie może być ujemne, otrzymano {deadband}.")
        self.deadband = float(deadband)
        self._last: list[float] | None = None

    def reset(self) -> None:
        self._last = None

    def update(self, values: Sequence[float]) -> list[float]:
        vals = [float(v) for v in values]
        if self._last is None:
            self._last = list(vals)
            return list(self._last)
        if len(vals) != len(self._last):
            raise ValueError(
                f"Niezgodna liczba kanałów: oczekiwano {len(self._last)}, otrzymano {len(vals)}."
            )
        if self.deadband == 0.0:
            self._last = list(vals)
            return list(self._last)
        out: list[float] = []
        for v, prev in zip(vals, self._last):
            if abs(v - prev) >= self.deadband:
                out.append(v)
            else:
                out.append(prev)
        self._last = out
        return list(self._last)


def smoothing(cutoff_hz, dt: float):
    """Waga nowej próbki filtra dolnoprzepustowego pierwszego rzędu."""
    r = 2 * math.pi * cutoff_hz * dt
    return r / (r + 1)


class OneEuroFilter:
    """Pasmo rośnie z prędkością: spokojna dłoń jest mocno wygładzana, szybka ma małe opóźnienie."""

    def __init__(self, min_cutoff_hz: float = 1.0, beta: float = 0.02, derivative_hz: float = 1.0) -> None:
        if not min_cutoff_hz > 0 or not beta >= 0 or not derivative_hz > 0:
            raise ValueError("Pasmo musi być dodatnie, a beta nieujemna.")
        self.min_cutoff, self.beta, self.derivative = min_cutoff_hz, beta, derivative_hz
        self.reset()

    def reset(self) -> None:
        self._state: np.ndarray | None = None
        self._speed: np.ndarray | None = None

    def update(self, values: Sequence[float], dt: float = STEP_S) -> list[float]:
        x = np.asarray(values, float)
        if self._state is None:
            self._state, self._speed = x, np.zeros_like(x)
            return x.tolist()
        if x.shape != self._state.shape:
            raise ValueError(f"Niezgodna liczba kanałów: oczekiwano {len(self._state)}, otrzymano {len(x)}.")
        # Prędkość liczona z różnicy surowych próbek i poprzedniego wyniku, jak w pracy źródłowej.
        a = smoothing(self.derivative, dt)
        self._speed = a * (x - self._state) / dt + (1 - a) * self._speed
        a = smoothing(self.min_cutoff + self.beta * np.abs(self._speed), dt)
        self._state = a * x + (1 - a) * self._state
        return self._state.tolist()


class KalmanFilter:
    """Osobny filtr kąta i prędkości dla każdego kanału, z losowym przyspieszeniem dłoni."""

    def __init__(self, noise_deg: float = 1.0, accel_deg_s2: float = 100.0) -> None:
        if not noise_deg > 0 or not accel_deg_s2 > 0:
            raise ValueError("Odchylenia filtra Kalmana muszą być dodatnie.")
        self.r, self.q = noise_deg**2, accel_deg_s2**2
        self.reset()

    def reset(self) -> None:
        self._state: np.ndarray | None = None  # wiersze: kąt, prędkość
        self._cov = np.zeros((2, 2))  # wspólna, bo kanały mają te same odchylenia

    def update(self, values: Sequence[float], dt: float = STEP_S) -> list[float]:
        x = np.asarray(values, float)
        if self._state is None:
            self._state = np.vstack([x, np.zeros_like(x)])
            self._cov = np.diag([self.r, 1e4])
            return x.tolist()
        if x.shape != self._state[0].shape:
            raise ValueError(
                f"Niezgodna liczba kanałów: oczekiwano {self._state.shape[1]}, otrzymano {len(x)}."
            )
        move = np.array([[1.0, dt], [0.0, 1.0]])
        push = np.array([dt * dt / 2, dt])
        state = move @ self._state
        cov = move @ self._cov @ move.T + self.q * np.outer(push, push)
        gain = cov[:, 0] / (cov[0, 0] + self.r)
        self._state = state + np.outer(gain, x - state[0])
        self._cov = cov - np.outer(gain, cov[0])
        return self._state[0].tolist()


class NoiseDeadband:
    """Martwa strefa dopasowana do drżenia, osobno dla każdego kanału.

    Drżenie to odchylenie standardowe drugich różnic w ruchomym oknie. Jednostajny ruch go nie
    powiększa. Wynik podąża za sygnałem w odległości strefy, więc po jej opuszczeniu nie skacze.
    """

    WINDOW = 15
    SIGMAS = 3.0

    def __init__(self, low: float = 1.0, high: float = 4.0) -> None:
        if not 0 <= low <= high:
            raise ValueError("Granice martwej strefy muszą rosnąć.")
        self.low, self.high = low, high
        self.reset()

    def reset(self) -> None:
        self._rows: deque = deque(maxlen=self.WINDOW)
        self._last: np.ndarray | None = None
        self.width: list[float] = []

    def noise(self) -> np.ndarray:
        """Odchylenie standardowe drżenia. Wariancja drugiej różnicy szumu białego to 6 wariancji szumu."""
        data = np.asarray(self._rows)
        if len(data) < 5:
            return np.zeros(data.shape[1])
        return np.std(np.diff(data, 2, axis=0), axis=0) / math.sqrt(6)

    def update(self, values: Sequence[float], raw: Sequence[float] | None = None) -> list[float]:
        """raw to sygnał przed wygładzaniem, z którego mierzy się drżenie."""
        x = np.asarray(values, float)
        if self._last is not None and x.shape != self._last.shape:
            raise ValueError(f"Niezgodna liczba kanałów: oczekiwano {len(self._last)}, otrzymano {len(x)}.")
        self._rows.append(np.asarray(values if raw is None else raw, float))
        width = np.clip(self.SIGMAS * self.noise(), self.low, self.high)
        self.width = width.tolist()
        self._last = x if self._last is None else np.clip(self._last, x - width, x + width)
        return self._last.tolist()


class Recovery:
    """Ogranicza prędkość po przerwie, aż polecenie dogoni dłoń. Potem nie zmienia sygnału."""

    CAUGHT_DEG = 0.5
    LONGEST_S = 0.1  # długi odstęp klatek nie daje większego kroku

    def __init__(self, speed_deg_s: float, bypass_channels: Collection[int] = (5,)) -> None:
        self.speed, self.bypass = speed_deg_s, frozenset(bypass_channels)
        self.last: list[float] | None = None
        self.active = False

    def start(self, reference: Sequence[float] | None = None) -> None:
        """reference to znana pozycja ramienia. Bez niej liczy się ostatnie polecenie."""
        if reference is not None:
            self.last = [float(v) for v in reference]
        self.active = self.speed > 0 and self.last is not None

    def update(self, angles: Sequence[float], dt: float) -> list[float]:
        out = [float(v) for v in angles]
        if self.active and self.last is not None:
            step = self.speed * min(max(dt, 0.0), self.LONGEST_S)
            for i, (goal, last) in enumerate(zip(angles, self.last)):
                if i not in self.bypass:
                    out[i] = min(max(goal, last - step), last + step)
            self.active = any(abs(a - b) > self.CAUGHT_DEG for a, b in zip(out, angles))
        self.last = list(out)
        return out


def smoother(cfg: FilterConfig):
    """Wygładzanie wybrane w konfiguracji."""
    if cfg.kind == "one_euro":
        return OneEuroFilter(cfg.min_cutoff_hz, cfg.beta)
    if cfg.kind == "kalman":
        return KalmanFilter(cfg.kalman_noise_deg, cfg.kalman_accel_deg_s2)
    return EMAFilter(cfg.ema_alpha)


class AngleFilter:
    """Złożony filtr kątów: wygładzanie → martwa strefa → przycięcie do limitów kanałów.

    Kanały wymienione w ``bypass_channels`` (domyślnie kanał 5 – chwytak)
    omijają wygładzanie i martwą strefę, aby komendy otwórz/zamknij były natychmiastowe,
    ale nadal podlegają przycięciu do limitów.
    """

    def __init__(
        self,
        alpha: float = 0.3,
        deadband: float = 1.0,
        limits: Sequence[tuple[float, float]] | None = None,
        bypass_channels: Collection[int] = (5,),
        *,
        smooth=None,
        adaptive: NoiseDeadband | None = None,
    ) -> None:
        self.smooth = EMAFilter(alpha=alpha) if smooth is None else smooth
        self.deadband = DeadbandFilter(deadband=deadband) if adaptive is None else adaptive
        self.limits = list(limits) if limits is not None else None
        self.bypass_channels = frozenset(bypass_channels)

    @classmethod
    def from_config(cls, cfg: AppConfig) -> AngleFilter:
        bypass = () if cfg.filter.filter_gripper else (5,)
        return cls(
            alpha=cfg.filter.ema_alpha,
            deadband=cfg.filter.deadband_deg,
            limits=cfg.joint_limits,
            bypass_channels=bypass,
            smooth=smoother(cfg.filter),
            adaptive=NoiseDeadband(
                cfg.filter.deadband_deg, max(cfg.filter.deadband_deg, cfg.filter.max_deadband_deg)
            )
            if cfg.filter.adaptive_deadband
            else None,
        )

    def reset(self) -> None:
        self.smooth.reset()
        self.deadband.reset()

    def update(self, angles: Sequence[float], dt: float = STEP_S) -> list[float]:
        """dt to czas od poprzedniej próbki. EMA z założenia liczy klatki, a nie sekundy."""
        raw = [float(a) for a in angles]
        smoothed = self.smooth.update(raw) if isinstance(self.smooth, EMAFilter) else self.smooth.update(raw, dt)
        if isinstance(self.deadband, NoiseDeadband):
            filtered = self.deadband.update(smoothed, raw)
        else:
            filtered = self.deadband.update(smoothed)
        out = [
            raw[i] if i in self.bypass_channels else filtered[i]
            for i in range(len(raw))
        ]
        if self.limits is not None:
            if len(out) != len(self.limits):
                raise ValueError(
                    f"Niezgodna liczba kanałów ({len(out)}) z liczbą limitów ({len(self.limits)})."
                )
            out = [
                max(lo, min(hi, val))
                for val, (lo, hi) in zip(out, self.limits)
            ]
        return out

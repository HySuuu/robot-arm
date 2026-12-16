"""Filtry wygładzające sygnał kątów przegubów (EMA + martwa strefa)."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from host.config import AppConfig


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


class AngleFilter:
    """Złożony filtr kątów: EMA → martwa strefa → przycięcie do limitów kanałów.

    Kanały wymienione w ``bypass_channels`` (domyślnie kanał 5 – chwytak)
    omijają EMA i martwą strefę, aby komendy otwórz/zamknij były natychmiastowe,
    ale nadal podlegają przycięciu do limitów.
    """

    def __init__(
        self,
        alpha: float = 0.3,
        deadband: float = 1.0,
        limits: Sequence[tuple[float, float]] | None = None,
        bypass_channels: Collection[int] = (5,),
    ) -> None:
        self.ema = EMAFilter(alpha=alpha)
        self.deadband = DeadbandFilter(deadband=deadband)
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
        )

    def reset(self) -> None:
        self.ema.reset()
        self.deadband.reset()

    def update(self, angles: Sequence[float]) -> list[float]:
        raw = [float(a) for a in angles]
        smoothed = self.ema.update(raw)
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

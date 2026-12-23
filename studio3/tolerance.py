"""O ile klocek może się przesunąć od obserwacji do chwytu. Geometria R2, bez pomiaru wydruków."""

import argparse
from dataclasses import dataclass
from math import cos, radians, sin

from .alignment import ANGLE_DEG, SPREAD_MM

EPS = 1e-6


@dataclass(frozen=True)
class Jaws:
    """Klocek jest chwytany za czoła. Wartości z trasy w tower.py i CAD, nie z suwmiarki."""

    open_mm: float = 87.0  # rozwarcie przy opuszczaniu
    play_mm: float = 0.0  # suma luzów obu szczęk
    reserve_mm: float = 1.0  # założony błąd obrazu i pozycjonowania
    length_mm: float = 75.0
    width_mm: float = 25.0

    def __post_init__(self):
        if not self.length_mm < self.open_mm <= 90 or not 0 <= self.play_mm <= 10 or not 0 <= self.reserve_mm <= 6:
            raise ValueError("Rozwarcie musi przekraczać długość klocka i mieścić się w 90 mm, luz w 0–10 mm.")

    def along(self, angle=0.0):
        """Dopuszczalne przesunięcie wzdłuż osi zamykania. Zamknięcie szczęk je usuwa."""
        a = radians(abs(angle))
        span = self.length_mm * cos(a) + self.width_mm * sin(a)
        return max(0.0, (self.open_mm - span - self.play_mm) / 2 - self.reserve_mm)

    def check(self, dx, dy, yaw, turn):
        """Pusty tekst oznacza, że plan z poprzedniej obserwacji nadal pasuje.

        Błędu w poprzek i obrotu szczęki nie usuwają. Trafiłby do wieży, dlatego
        obowiązują limity pomiaru podstawy.
        """
        c, s = cos(radians(yaw)), sin(radians(yaw))
        along, across = abs(dx * c + dy * s), abs(-dx * s + dy * c)
        if turn > ANGLE_DEG + EPS:
            return f"obrót o {turn:.1f}°, limit {ANGLE_DEG:g}°"
        if across > SPREAD_MM + EPS:
            return f"przesunięcie w poprzek chwytu o {across:.1f} mm, limit {SPREAD_MM:g} mm"
        limit = self.along(turn)
        if along > limit + EPS:
            return f"przesunięcie wzdłuż chwytu o {along:.1f} mm, limit {limit:.1f} mm"
        return ""


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tolerancja chwytu klocka z wymiarów zmierzonych suwmiarką")
    parser.add_argument("--open", type=float, default=87, help="Rozwarcie szczęk przy zadanych 87 mm [mm]")
    parser.add_argument("--play", type=float, default=0, help="Suma luzów obu szczęk [mm]")
    parser.add_argument("--reserve", type=float, default=1, help="Błąd obrazu i pozycjonowania [mm]")
    parser.add_argument("--length", type=float, default=75, help="Długość klocka [mm]")
    args = parser.parse_args(argv)
    try:
        jaws = Jaws(args.open, args.play, args.reserve, args.length)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Wzdłuż chwytu: {jaws.along():.1f} mm bez obrotu, {jaws.along(ANGLE_DEG):.1f} mm przy {ANGLE_DEG:g}°")
    print(f"W poprzek: {SPREAD_MM:g} mm • obrót: {ANGLE_DEG:g}°")


if __name__ == "__main__":
    main()

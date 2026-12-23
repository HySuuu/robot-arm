"""Powierzchnie styku w próbach chwytu. Wartości są założeniami do czasu pomiaru."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Surface:
    """friction to udział powierzchni: tarcie pary jest iloczynem dwóch udziałów."""

    friction: float
    stiffness: float = math.inf  # N/m na całą powierzchnię styku, inf dla sztywnej
    damping: float = 0.0  # N·s/m

    def __post_init__(self):
        if not 0 <= self.friction <= 2 or not self.stiffness > 0 or not 0 <= self.damping < math.inf:
            raise ValueError("Niepoprawne parametry powierzchni")


SURFACES = {
    "drewno": Surface(0.74),
    "guma": Surface(0.81, 20000.0, 20.0),
    "taśma antypoślizgowa": Surface(1.0, 60000.0, 30.0),
    "wydruk PETG": Surface(0.41),
    "stół": Surface(0.74),
}


def pair(first: Surface, second: Surface) -> float:
    """Współczynnik tarcia między dwiema powierzchniami."""
    return first.friction * second.friction


def compression(surface: Surface, force_n: float) -> float:
    """Ugięcie okładziny pod naciskiem w spoczynku [mm]."""
    return force_n / surface.stiffness * 1000

"""Typy jednostek. mypy odróżnia stopnie od radianów i kąt ramienia od kąta serwa.

W działaniu programu to zwykłe liczby float. Wynik działania na dwóch wartościach
ma typ float i trzeba go ponownie oznaczyć, np. Deg(a + b).
"""

import math
from typing import NewType

Deg = NewType("Deg", float)  # kąt geometryczny ogniwa
ServoDeg = NewType("ServoDeg", float)  # kąt zadany serwu, 0–180
Rad = NewType("Rad", float)
Mm = NewType("Mm", float)


def to_rad(angle: Deg) -> Rad:
    return Rad(math.radians(angle))


def to_deg(angle: Rad) -> Deg:
    return Deg(math.degrees(angle))

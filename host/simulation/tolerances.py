"""Niedokładność wydruku i kątów w ocenie odstępów. Wymiary w mm, kąty w stopniach."""

import csv
from dataclasses import dataclass, field

import numpy as np

from host.simulation.pairs import GROUPS

COLUMNS = ["czesc", "nominalnie_mm", "zmierzono_mm"]


@dataclass(frozen=True)
class Tolerances:
    """Wartości domyślne to założenia do czasu pomiaru suwmiarką i próby serw."""

    print_mm: float = 0.3  # odchyłka jednej powierzchni wydruku
    joint_deg: float = 1.0  # błąd ustawienia każdej osi
    caliper_mm: float = 0.05
    measured: dict = field(default_factory=dict)

    def __post_init__(self):
        values = [self.print_mm, self.joint_deg, self.caliper_mm, *self.measured.values()]
        if not np.isfinite(values).all() or min(values) < 0:
            raise ValueError("Tolerancje muszą być liczbami nieujemnymi")
        if unknown := set(self.measured) - set(GROUPS):
            raise ValueError(f"Nieznana część: {', '.join(sorted(unknown))}")

    def surface(self, part):
        return self.measured.get(part, self.print_mm if part in GROUPS else 0.0)

    def motion(self, parts, gap):
        """Zmiana odstępu przy błędzie osi, w pierwszym przybliżeniu wzdłuż linii odstępu."""
        if gap.points is None or gap.mm == 0:
            return 0.0
        a, b = gap.points
        normal = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        first, second = GROUPS[gap.first], GROUPS.get(gap.second, 0)
        # Ruszają się osie między zespołami, a ramię porusza się od strony chwytaka.
        point = a if first > second else b
        total = 0.0
        for level, origin, axis in axes(parts):
            if min(first, second) < level <= max(first, second):
                total += abs(np.dot(normal, np.cross(axis, point - origin)))
        return float(total * np.radians(self.joint_deg))

    def margin(self, parts, gap):
        return self.surface(gap.first) + self.surface(gap.second) + self.motion(parts, gap)

    def state(self, parts, gap):
        if gap.mm == 0:
            return "kontakt"
        return "w tolerancji" if gap.mm <= self.margin(parts, gap) else "wolne"


def axes(parts):
    """Osie obrotu: zespół poruszany przez oś, punkt i kierunek."""
    base, links, grip, _ = parts.frames
    yield 1, np.zeros(3), base[:, 2]
    for level, (origin, frame) in enumerate(links, 2):
        yield level, origin, frame[:, 1]
    yield 5, links[-1][0], grip[:, 0]


def read_measurements(path, caliper_mm=0.05):
    """Największa odchyłka części podzielona na dwie powierzchnie, powiększona o błąd suwmiarki."""
    with open(path, encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src, delimiter=";")
        if reader.fieldnames != COLUMNS:
            raise ValueError("Wymagane kolumny: " + ";".join(COLUMNS))
        result = {}
        for number, row in enumerate(reader, 2):
            try:
                nominal, actual = (float(row[key].replace(",", ".")) for key in COLUMNS[1:])
            except (AttributeError, TypeError, ValueError) as exc:
                raise ValueError(f"Wiersz {number}: podaj dwie liczby") from exc
            part = row["czesc"]
            if part not in GROUPS:
                raise ValueError(f"Wiersz {number}: nieznana część {part}")
            if not (np.isfinite([nominal, actual]).all() and min(nominal, actual) > 0):
                raise ValueError(f"Wiersz {number}: wymiary muszą być dodatnie")
            # Różnica powyżej 2 mm to raczej pomyłka w pomiarze niż dokładność druku.
            if abs(actual - nominal) > 2:
                raise ValueError(f"Wiersz {number}: różnica ponad 2 mm, powtórz pomiar")
            result[part] = max(result.get(part, 0.0), abs(actual - nominal) / 2 + caliper_mm)
    return result

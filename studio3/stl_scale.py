"""Kontrola jednostek pliku STL na podstawie wymiarów bryły. Niczego nie skaluje. Bez Qt."""

from dataclasses import dataclass
from pathlib import Path
import struct

import numpy as np

from host.simulation.assembly import STL

LIMIT = 64_000_000
UNITS = {25.4: "cale", 10.0: "centymetry", 1000.0: "metry", 0.001: "mikrometry"}  # mnożnik do mm
SPAN = 5.0, 400.0  # zwykły największy wymiar części drukowanej tego ramienia
CLOSE = 0.02


@dataclass(frozen=True)
class Scale:
    name: str
    size: tuple  # X, Y, Z z pliku
    triangles: int
    factor: float | None = None  # przez ile pomnożyć, aby otrzymać mm; None, gdy nie wiadomo
    warning: str = ""

    @property
    def ok(self):
        return not self.warning

    def text(self):
        size = " × ".join(f"{v:.4g}" for v in self.size)
        return f"{self.name}: {size}, {self.triangles} trójkątów. {self.warning or 'Skala poprawna.'}"


def load(path):
    """Trójkąty z binarnego lub tekstowego STL."""
    path = Path(path)
    if path.stat().st_size > LIMIT:
        raise ValueError("Plik STL przekracza 64 MB.")
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if count and len(data) == 84 + 50 * count:
        tri = np.frombuffer(data, "<3f4,(3,3)<f4,<u2", offset=84)["f1"].astype(float)
    elif data.lstrip()[:5].lower() == b"solid":
        words = [line.split()[1:4] for line in data.splitlines() if line.strip().lower().startswith(b"vertex")]
        try:
            tri = np.array(words, float).reshape(-1, 3, 3)
        except ValueError as exc:
            raise ValueError(f"Uszkodzony STL: {path.name}") from exc
    else:
        raise ValueError(f"To nie jest poprawny plik STL: {path.name}")
    if not len(tri) or not np.isfinite(tri).all():
        raise ValueError(f"Brak poprawnych trójkątów: {path.name}")
    return tri


def original(name):
    """Plik z repozytorium o tej samej nazwie, także z dopiskiem „ (1)” po pobraniu."""
    stem = Path(name).stem
    head, _, tail = stem.rpartition(" (")
    if head and tail.endswith(")") and tail[:-1].isdigit():
        stem = head
    found = STL / (stem + ".stl")
    return found if found.is_file() else None


def check(path, reference=None):
    """reference to plik o znanej skali. Bez niego używany jest STL z repozytorium o tej samej nazwie."""
    path = Path(path)
    tri = load(path)
    size = np.ptp(tri.reshape(-1, 3), axis=0)
    row = dict(name=path.name, size=tuple(map(float, size)), triangles=len(tri))
    if size.max() <= 0:
        return Scale(**row, warning="Bryła ma zerowy rozmiar.")
    known = Path(reference) if reference else original(path.name)
    if known:
        # Porównanie posortowanych wymiarów nie zależy od obrotu pliku o 90°.
        wanted = np.sort(np.ptp(load(known).reshape(-1, 3), axis=0))
        ratio = wanted / np.maximum(np.sort(size), 1e-12)
        factor = float(np.median(ratio))
        if np.ptp(ratio) > CLOSE * factor:
            return Scale(**row, warning=f"Inne proporcje niż {known.name}. To może być inna wersja części.")
        if abs(factor - 1) <= CLOSE:
            return Scale(**row, factor=1.0)
        unit = next((n for f, n in UNITS.items() if abs(factor / f - 1) <= CLOSE), None)
        cause = f"Plik wygląda na zapisany w innej jednostce ({unit})" if unit else "Część ma inną wielkość niż wzór"
        return Scale(**row, factor=factor, warning=f"{cause}. Do mm trzeba pomnożyć przez {factor:.4g}.")
    largest = float(size.max())
    if SPAN[0] <= largest <= SPAN[1]:
        return Scale(**row, factor=1.0)
    fits = [(f, n) for f, n in UNITS.items() if SPAN[0] <= largest * f <= SPAN[1]]
    guess = " lub ".join(f"{n} (× {f:g})" for f, n in fits)
    text = f"Największy wymiar {largest:.4g} mm jest nietypowy." + (f" Możliwa jednostka: {guess}." if guess else "")
    return Scale(**row, factor=fits[0][0] if len(fits) == 1 else None, warning=text)

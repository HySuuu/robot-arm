"""Kontrola plików STL przypisanych do profilu narzędzia."""

from functools import lru_cache
import hashlib

from host.simulation.assembly import STL


@lru_cache(maxsize=64)
def digest(name):
    return hashlib.sha256((STL / f"{name}.stl").read_bytes()).hexdigest()


def verify(tool):
    """Inny plik STL niż w profilu oznacza inną geometrię kolizyjną, więc zgłasza ValueError."""
    for name, expected in tool.stl:
        try:
            same = digest(name) == expected
        except OSError as exc:
            raise ValueError(f"Brak pliku {name}.stl") from exc
        if not same:
            raise ValueError(f"Plik {name}.stl różni się od zapisanego w profilu {tool.name}")

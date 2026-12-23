"""Szablony stanowisk: gotowe układy obiektów i zapis własnych w JSON. Bez Qt."""

from dataclasses import dataclass, field, replace
import json
from pathlib import Path

from host.simulation.tower import slot
from host.simulation.workbench import SHAPES, Obstacle, record
from host.stand import MAT_CORNERS

from .autonomy_sim import table
from .export import write

FORMAT = "robotarm-stanowisko"
SUFFIX = ".stanowisko.json"
LIMIT = 256_000


@dataclass(frozen=True)
class Station:
    name: str
    note: str = ""
    objects: tuple = field(default=())
    pose: tuple | None = None

    def __post_init__(self):
        if not isinstance(self.name, str) or not 0 < len(self.name.strip()) <= 60:
            raise ValueError("Nazwa stanowiska musi mieć od 1 do 60 znaków.")
        if not isinstance(self.note, str) or len(self.note) > 500:
            raise ValueError("Opis stanowiska może mieć do 500 znaków.")
        if len(self.objects) > 24:
            raise ValueError("Maksymalnie 24 obiekty.")


def built_in(cfg):
    """Stanowiska z wymiarami klocka i położeniem wieży z konfiguracji."""
    size = cfg.block
    tower = tuple(slot(i, size).obstacle() for i in range(9))
    x0, y0 = MAT_CORNERS.min(0)
    x1, y1 = MAT_CORNERS.max(0)
    middle = float((x0 + x1) / 2)

    def bin_(x, y, number):
        """Pojemnik 60 × 60 × 30 mm z czterech ścianek jako jedna grupa."""
        wall, side, high = 3, 60, 30
        edge = (side - wall) / 2
        rows = [(x, y - edge, side, wall), (x, y + edge, side, wall)]
        rows += [(x - edge, y, wall, side - 2 * wall), (x + edge, y, wall, side - 2 * wall)]
        return tuple(Obstacle(SHAPES[0], a, b, 0, n, m, high, 0, group=number) for a, b, n, m in rows)

    return (
        Station("Klocki na blacie", "5 klocków w zasięgu ramienia.",
                tuple(replace(b, size=size).obstacle() for b in table(5))),
        Station("Gotowa wieża", "9 klocków w trzech warstwach, jedna grupa.",
                tuple(Obstacle(**{**record(o), "group": 1}) for o in tower)),
        Station("Przeniesienie z przeszkodą", "Klocek i słupek 24 × 24 × 80 mm na drodze do celu.",
                (Obstacle(SHAPES[2], 230, -85, 0, *size.size, 0), Obstacle(SHAPES[0], 235, 0, 0, 24, 24, 80, 0))),
        Station("Mata i pojemniki", "Trzy figury na macie i dwa pojemniki, każdy jako grupa.",
                (Obstacle(SHAPES[0], middle, 60, 0, 25, 25, 15, 0), Obstacle(SHAPES[1], middle, 0, 0, 25, 25, 15, 0),
                 Obstacle(SHAPES[0], middle, -60, 0, 40, 22, 15, 30),
                 *bin_(110, float(y1) + 90, 1), *bin_(110, float(y0) - 90, 2))),
    )  # fmt: skip


def dumps(station):
    data = dict(format=FORMAT, version=1, name=station.name.strip(), note=station.note)
    data["objects"] = [record(o) for o in station.objects]
    if station.pose is not None:
        data["pose"] = [float(v) for v in station.pose]
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)


def save(path, station):
    write(path, [dumps(station).encode("utf-8")])


def read(path, cfg):
    from .projects import objects
    from .trajectory import check_pose

    path = Path(path)
    if path.stat().st_size > LIMIT:
        raise ValueError("Szablon przekracza 256 kB.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("version") != 1:
            raise ValueError("Wymagany szablon stanowiska w wersji 1.")
        if extra := set(data) - {"format", "version", "name", "note", "objects", "pose"}:
            raise ValueError(f"Nieznane pole szablonu: {sorted(extra)[0]}")
        pose = data.get("pose")
        if pose is not None:
            check_pose(cfg, pose)
            pose = tuple(pose)
        return Station(data["name"], data.get("note", ""), tuple(objects(data["objects"])), pose)
    except (KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Uszkodzony szablon stanowiska.") from exc


def find(text, cfg):
    """Szablon po nazwie wbudowanej, początku tej nazwy albo ścieżce pliku."""
    wanted = text.casefold().strip()
    found = [s for s in built_in(cfg) if s.name.casefold().startswith(wanted)] if wanted else []
    if len(found) == 1:
        return found[0]
    if not found and Path(text).is_file():
        return read(text, cfg)
    names = ", ".join(s.name for s in built_in(cfg))
    raise ValueError(f"Nie ma szablonu „{text}”. Dostępne: {names} albo ścieżka pliku.")

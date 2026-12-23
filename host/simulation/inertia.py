"""Masy, środki mas i tensory bezwładności pięciu ruchomych brył. Jednostki SI.

Masy pochodzą z budżetu R2 lub z sekcji masses. Kształt wydruków z plików STL przy stałej gęstości.
"""

from dataclasses import dataclass

import numpy as np

from host.config.models import MOUNT_MM
from host.simulation.assembly import assembly, mesh
from host.simulation.hardware_view import SERVOS, drives
from host.simulation.loads import TOOL_PARTS, budget, share
from host.simulation.pairs import EXTRA

BODIES = ("obrotnica", "ramię", "przedramię", "nadgarstek", "chwytak")
OWNER = {
    "obrotnica": 0, "wspornik_A": 0, "wspornik_B": 0,
    "ramie": 1, "czop0": 1,
    "przedramie": 2, "czop1": 2,
    "nadgarstek": 3, "czop2": 3,
}  # fmt: skip
SHOULDER_SERVO = 60.0  # g, LF20MG, jak servo2 w budżecie
FITTINGS = 40.0  # mm, zastępczy sześcian osprzętu
BLOCK = (0.015, 0.025, 0.075)  # m, klocek chwycony na szerokości 25 mm, w osiach chwytaka
GRIP = 0.006  # m, środek ładunku przed końcówką


@dataclass(frozen=True)
class Body:
    """Masa [kg], środek masy [m] i tensor względem środka masy [kg·m²] w osiach bryły."""

    mass: float
    center: np.ndarray
    inertia: np.ndarray


def tensor(triangles):
    """Objętość [mm³], środek i tensor bryły o gęstości 1 z sumy czworościanów."""
    t = np.asarray(triangles, float)
    volumes = np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    volume = volumes.sum()
    center = volumes @ t.sum(1) / 4 / volume
    t = t - center
    volumes = np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    total = t.sum(1)
    second = np.einsum("n,nij,nik->jk", volumes, t, t) + np.einsum("n,nj,nk->jk", volumes, total, total)
    second /= 20
    sign = np.sign(volume)
    return abs(volume), center, sign * (np.trace(second) * np.eye(3) - second)


def cuboid(mass, size):
    size = np.asarray(size, float)
    return mass / 12 * np.diag(size @ size - size**2)


def combine(items):
    """Bryła złożona z (masa, środek, tensor) według twierdzenia Steinera."""
    masses = np.array([m for m, _, _ in items])
    centers = np.array([c for _, c, _ in items])
    center = masses @ centers / masses.sum()
    inertia = np.zeros((3, 3))
    for m, c, i in items:
        d = c - center
        inertia += i + m * (d @ d * np.eye(3) - np.outer(d, d))
    return Body(float(masses.sum()), center, inertia)


def components(cfg, fraction=None, density=1.27, opening=90.0):
    """Elementy każdej bryły: nazwa -> (nr bryły, masa [g], środek [mm], tensor [g·mm²])."""
    rows = budget(fraction, tool=cfg.tool)[0]
    weighed = cfg.tool.mass
    parts, _, _ = assembly([90, 75, 110, 90, 90, opening], cfg)
    base, links, grip, _ = parts.frames
    frames = [(links[0][0], base), *links, (links[2][0], grip)]
    result = {}

    def add(name, body, mass, center, axes, inertia):
        origin, local = frames[body]
        turn = local.T @ axes
        result[name] = body, mass, local.T @ (np.asarray(center) - origin), turn @ inertia @ turn.T

    for name, (stl, axes, origin) in parts.poses.items():
        if name.startswith(EXTRA) or (weighed and name in TOOL_PARTS):
            continue
        body = 4 if name in rows and name not in OWNER else OWNER.get(name)
        if body is None:
            continue
        volume, center, inertia = tensor(mesh(stl))
        mass = rows[name][0] if name in rows else cfg.masses.get(name, volume / 1000 * density * share(name, fraction))
        add(name, body, mass, origin + axes @ center, axes, inertia * mass / volume)
    for i, (origin, axes, kind, _) in enumerate(drives(parts.frames)[1:], 1):
        length, width, shaft, _, _, flange, height, _ = SERVOS[kind]
        name = f"servo{i}"
        if weighed and name in TOOL_PARTS:
            continue
        mass = cfg.masses.get(name, rows[name][0] if name in rows else SHOULDER_SERVO)
        center = origin + axes @ [shaft - length / 2, 0, height / 2 - flange]
        add(name, i - 1, mass, center, axes, cuboid(mass, (length, width, height)))
    rod, arm = links[0]
    add("pret", 1, rows["pret"][0], rod + arm @ [125, 0, 0], arm, cuboid(rows["pret"][0], (4, 150, 4)))
    if weighed:
        xx, yy, zz, xy, xz, yz = weighed.inertia_g_mm2
        inertia = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])
        add("narzedzie", 4, weighed.mass_g, links[2][0] + grip @ weighed.com_mm, grip, inertia)
        return result
    mount = links[2][0] + grip @ [MOUNT_MM, 0, 0]
    add("osprzet", 4, rows["osprzet"][0], mount, grip, cuboid(rows["osprzet"][0], (FITTINGS,) * 3))
    return result


def bodies(cfg, **options):
    """Pięć brył w kolejności BODIES. Początek obrotnicy i ramienia leży na osi barku."""
    groups = [[] for _ in BODIES]
    for body, mass, center, inertia in components(cfg, **options).values():
        groups[body].append((mass * 1e-3, center * 1e-3, inertia * 1e-9))
    return [combine(group) for group in groups]

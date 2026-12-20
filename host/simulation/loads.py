"""Obciążenie statyczne w poziomie. Dane domyślne to scenariusz, nie pomiar."""

import math

import numpy as np

from host.config import load_config
from host.config.models import JAW_MM
from host.simulation.assembly import assembly, mesh


def solid(triangles):
    a, b, c = np.asarray(triangles, dtype=float).transpose(1, 0, 2)
    weights = np.einsum("ij,ij->i", a, np.cross(b, c))
    return abs(weights.sum()) / 6000, np.average((a + b + c)[:, 0] / 4, weights=weights)


def budget(fraction=0.65, masses=None, density=1.27):
    # Poziomy układ odniesienia do statyki, poza zakresem komend barku.
    cfg = load_config()
    parts = assembly([90, 0, 0, 90, 90, 90], cfg)[0]
    rows = {}
    for key, triangles in parts.items():
        if key.startswith(("podstawa", "wspornik", "adapter_", "gniazdo_", "pokretlo_")) or key == "obrotnica":
            continue
        volume, x = solid(triangles)
        full = key.startswith(("czop", "listwa", "zebatka"))
        group = 0 if key in ("ramie", "czop0") else 1 if key in ("przedramie", "czop1") else 2
        rows[key] = (float(volume * density * (1 if full else fraction)), float(x), group)
    k = cfg.kinematics
    elbow = k.l1_mm
    wrist = elbow + k.l2_mm
    mount = wrist + k.l_tool_mm - JAW_MM
    for name in ("adapter_Jenga", "gniazdo_nadgarstka", "pokretlo_blokady"):
        volume, _ = solid(mesh(name))
        rows[name] = (float(volume * density * fraction), wrist + 68, 2)
    rows.update(
        pret=(25, 125, 0),
        servo2=(60, elbow, 0),
        servo3=(55, wrist, 1),
        servo4=(14, wrist + 48, 2),
        servo5=(14, mount + 32, 2),
        osprzet=(35, mount, 2),
        klocek=(18, wrist + k.l_tool_mm - 6, 2),
    )
    for key, value in (masses or {}).items():
        if key not in rows or type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Błędna masa lub nazwa: {key}")
        rows[key] = (value, *rows[key][1:])
    moments = [
        sum(m * (x - origin) for m, x, g in rows.values() if g >= i) / 10000
        for i, origin in enumerate((0, elbow, wrist))
    ]
    return rows, moments


def springs(degrees):
    """Rozstaw w mm i podpisany moment pary w kgf·cm, dodatni unosi bark."""
    a = math.radians(degrees)
    x, z = 125 * math.cos(a), 125 * math.sin(a)
    length = math.hypot(-15 - x, 34 - z)
    force = 1.86 + 0.1 * (length - 79.2)
    return length, 2 * force * (34 * x + 15 * z) / length / 98.0665


def shoulder_load(moments, pitches):
    """Obrót odcinków poziomego modelu, środki mas na osiach ogniw."""
    a, b, c = moments
    gravity = sum(m * math.cos(math.radians(p)) for m, p in
                  zip((a - b, b - c, c), pitches))
    return gravity, gravity - springs(pitches[0])[1]

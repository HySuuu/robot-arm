"""Obciążenie statyczne w poziomie. Dane domyślne to scenariusz, nie pomiar."""

import math

import numpy as np

from host.config import load_config
from host.config.fitting import equip
from host.config.models import MOUNT_MM, SpringsConfig
from host.config.tools import JENGA
from host.simulation.assembly import assembly, mesh
from host.simulation.pairs import EXTRA, GROUPS
from host.simulation.springs import pair_moment, pull

MODEL = SpringsConfig()
SERVO_MM = {"jenga": MOUNT_MM + 32, "adaptacyjny": 108.5}  # wał serwa chwytaka od osi nadgarstka
TOOL_PARTS = {n for n, g in GROUPS.items() if g == 5} | {"servo5", "osprzet"}
TURRET = ("obrotnica", "wspornik_A", "wspornik_B", "servo1")


# Udział materiału z ustawień druku (tools.mass_model), tymczasowo do czasu zważenia części.
SHARE = dict(
    obrotnica=0.76, wspornik_A=0.73, wspornik_B=0.74, ramie=0.83, przedramie=0.82, nadgarstek=0.80,
    chwytak_baza=0.87, szczeka_przednia=0.83, szczeka_tylna=0.84, adapter_Jenga=0.85, gniazdo_nadgarstka=0.83,
    pokretlo_blokady=0.99, zebatka=1.0, listwa_przednia=1.0, listwa_tylna=1.0, czop0=1.0, czop1=1.0, czop2=1.0,
)  # fmt: skip
SHARE_ADAPTIVE = dict(korpus_adaptacyjny=0.91, palec_napedowy=0.85, palec_bierny=0.83, stopka_A=0.90, stopka_B=0.90)


def share(name, fraction=None):
    """Udział materiału w objętości części. fraction zastępuje udział części niepełnych."""
    value = {**SHARE, **SHARE_ADAPTIVE}[name]
    return value if fraction is None or value == 1 else fraction


def solid(triangles):
    a, b, c = np.asarray(triangles, dtype=float).transpose(1, 0, 2)
    weights = np.einsum("ij,ij->i", a, np.cross(b, c))
    return abs(weights.sum()) / 6000, np.average((a + b + c)[:, 0] / 4, weights=weights)


def budget(fraction=None, masses=None, density=1.27, tool=JENGA):
    """Elementy: masa [g], położenie wzdłuż poziomego ramienia [mm], ogniwo. Potem momenty barku, łokcia i nadgarstka."""
    # Poziomy układ odniesienia do statyki, poza zakresem komend barku.
    cfg = equip(load_config(), tool)
    parts = assembly([90, 0, 0, 90, 90, 90], cfg)[0]
    rows = {}
    for key, triangles in parts.items():
        if key.startswith(("podstawa", "wspornik", "adapter_", "gniazdo_", "pokretlo_", EXTRA)) or key == "obrotnica":
            continue
        volume, x = solid(triangles)
        group = 0 if key in ("ramie", "czop0") else 1 if key in ("przedramie", "czop1") else 2
        rows[key] = (float(volume * density * share(key, fraction)), float(x), group)
    k = cfg.kinematics
    elbow = k.l1_mm
    wrist = elbow + k.l2_mm
    mount = wrist + MOUNT_MM
    for name in ("adapter_Jenga", "gniazdo_nadgarstka", "pokretlo_blokady"):
        if name not in parts:
            continue
        volume, _ = solid(mesh(name))
        rows[name] = (float(volume * density * share(name, fraction)), wrist + 68, 2)
    rows.update(
        pret=(25, 125, 0),
        servo2=(60, elbow, 0),
        servo3=(55, wrist, 1),
        servo4=(14, wrist + 48, 2),
        servo5=(14, wrist + SERVO_MM[tool.kind], 2),
        osprzet=(35, mount, 2),
        klocek=(18, wrist + k.l_tool_mm - 6, 2),
    )
    if tool.mass:
        # Zważone narzędzie zastępuje wszystkie swoje części i osprzęt.
        for name in [n for n in rows if n in TOOL_PARTS]:
            del rows[name]
        rows["narzedzie"] = tool.mass.mass_g, wrist + tool.mass.com_mm[0], 2
    for key, value in {**cfg.masses, **(masses or {})}.items():
        if key in TURRET or (key in TOOL_PARTS and key not in rows):
            continue  # obraca się wokół pionu albo należy do innego lub zważonego narzędzia
        if key not in rows or type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Błędna masa lub nazwa: {key}")
        rows[key] = (value, *rows[key][1:])
    moments = [
        sum(m * (x - origin) for m, x, g in rows.values() if g >= i) / 10000
        for i, origin in enumerate((0, elbow, wrist))
    ]
    return rows, moments


def springs(degrees, pair=MODEL):
    """Długość dłuższej sprężyny w mm i podpisany moment pary w kgf·cm, dodatni unosi bark."""
    length = max(pull(degrees, pair.a)[0], pull(degrees, pair.b)[0])
    return float(length), float(pair_moment(degrees, pair))


def shoulder_load(moments, pitches, pair=MODEL):
    """Obrót odcinków poziomego modelu, środki mas na osiach ogniw."""
    a, b, c = moments
    gravity = sum(m * math.cos(math.radians(p)) for m, p in zip((a - b, b - c, c), pitches))
    return gravity, gravity - springs(pitches[0], pair)[1]

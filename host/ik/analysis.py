"""Wszystkie rozwiązania IK, przyczyny braku rozwiązania, zapas kątowy i osobliwości.

Solver z host.ik.solver zwraca jedną pozę i przycina ją do limitów. Tutaj nic nie jest przycinane.
"""

from dataclasses import dataclass
from enum import Enum
import math

import numpy as np

from host.config import AppConfig

EDGE = 1e-6  # tolerancja limitów osi w stopniach
AXES = ("podstawa", "bark", "łokieć", "nadgarstek", "obrót", "chwytak")


class Cause(Enum):
    """Kody przyczyn. Kolejność odpowiada kolejności sprawdzania."""

    DATA = "dane"
    BASE = "oś podstawy"
    FAR = "za daleko"
    NEAR = "za blisko"
    LIMIT = "limit osi"
    COLLISION = "kolizja"


@dataclass(frozen=True)
class Problem:
    cause: Cause
    amount: float = 0.0  # mm dla zasięgu, stopnie dla limitu
    axis: int | None = None
    pair: tuple[str, str] | None = None

    def __str__(self) -> str:
        if self.cause is Cause.DATA:
            return "Niepoprawne współrzędne lub kąt"
        if self.cause is Cause.BASE:
            return "Cel zbyt blisko osi podstawy dla tego narzędzia"
        if self.cause is Cause.FAR:
            return f"Cel {self.amount:.0f} mm poza zasięgiem"
        if self.cause is Cause.NEAR:
            return f"Cel {self.amount:.0f} mm za blisko barku"
        if self.cause is Cause.LIMIT and self.axis is not None:
            return f"Oś {self.axis + 1} ({AXES[self.axis]}) przekracza limit o {self.amount:.1f}°"
        return f"Kolizja • {' / '.join(self.pair or ())}"


class NoSolution(ValueError):
    """Brak rozwiązania. problems zawiera przyczyny dla rozwiązania najbliższego limitom."""

    def __init__(self, problems: tuple[Problem, ...]):
        super().__init__("; ".join(map(str, problems)))
        self.problems = problems

    @property
    def cause(self) -> Cause:
        return self.problems[0].cause


@dataclass(frozen=True)
class Solution:
    q: tuple[float, ...] | None  # sześć kątów serw albo None poza zasięgiem
    elbow: str  # góra albo dół
    back: bool  # podstawa obrócona tyłem do celu
    pitch: float
    roll: float
    problems: tuple[Problem, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.problems


def _wrap(angle: float) -> float:
    """Kąt w zakresie od −180 do 180°."""
    return (angle + 180) % 360 - 180


def solutions(
    xyz: tuple[float, float, float] | list[float] | np.ndarray,
    *,
    pitch: float,
    roll: float,
    cfg: AppConfig,
    grip: float = 90.0,
) -> list[Solution]:
    """Do czterech rozwiązań: łokieć w górę lub w dół, podstawa przodem lub tyłem do celu."""
    x, y, z = map(float, xyz)
    if not all(map(math.isfinite, (x, y, z, pitch, roll, grip))):
        return [Solution(None, "góra", False, pitch, roll, (Problem(Cause.DATA),))]
    k = cfg.kinematics
    _, side, up = cfg.tool.offset
    turn = math.radians(roll - 90)
    side, up = side * math.cos(turn) - up * math.sin(turn), side * math.sin(turn) + up * math.cos(turn)
    distance = math.hypot(x, y)
    result = []
    for back in (False, True):
        if distance <= abs(side) and side:
            result.append(Solution(None, "góra", back, pitch, roll, (Problem(Cause.BASE),)))
            continue
        r = math.sqrt(distance**2 - side**2) * (-1 if back else 1)
        base = 90 + math.degrees(math.atan2(y, x) - math.atan2(side, r))
        base = 90 + _wrap(base - 90)
        lean = 180 - pitch if back else pitch
        p = math.radians(lean)
        dr = r - k.l_tool_mm * math.cos(p) + up * math.sin(p)
        dz = z - k.l_tool_mm * math.sin(p) - up * math.cos(p) - k.z_base_mm
        reach = math.hypot(dr, dz)
        far, near = reach - (k.l1_mm + k.l2_mm), abs(k.l1_mm - k.l2_mm) - reach
        if far > EDGE or near > EDGE:
            problem = Problem(Cause.FAR, far) if far > 0 else Problem(Cause.NEAR, near)
            result.append(Solution(None, "góra", back, pitch, roll, (problem,)))
            continue
        cosine = (reach**2 - k.l1_mm**2 - k.l2_mm**2) / (2 * k.l1_mm * k.l2_mm)
        bend = math.acos(max(-1.0, min(1.0, cosine)))
        for elbow, sign in (("góra", -1), ("dół", 1)):
            q2 = sign * bend
            q1 = math.atan2(dz, dr) - math.atan2(k.l2_mm * math.sin(q2), k.l1_mm + k.l2_mm * math.cos(q2))
            shoulder, bent = _wrap(math.degrees(q1)), math.degrees(q2)
            wrist = _wrap(lean - shoulder - bent)
            q = (
                base,
                k.shoulder_zero_deg + k.shoulder_sign * shoulder,
                k.elbow_zero_deg + k.elbow_sign * bent,
                k.wrist_zero_deg + k.wrist_sign * wrist,
                roll,
                grip,
            )
            result.append(Solution(q, elbow, back, pitch, roll, limits(q, cfg)))
            if bend < 1e-9:
                break  # wyprostowane ramię, oba rozwiązania są takie same
    return result


def limits(q: tuple[float, ...], cfg: AppConfig) -> tuple[Problem, ...]:
    """Przekroczone limity, od największego."""
    over = [(max(j.min_deg - v, v - j.max_deg), i) for i, (v, j) in enumerate(zip(q, cfg.joints))]
    return tuple(Problem(Cause.LIMIT, a, i) for a, i in sorted(over, key=lambda o: -o[0]) if a > EDGE)


def closest(found: list[Solution]) -> Solution:
    """Rozwiązanie bez problemów albo z najmniejszym przekroczeniem."""

    def weight(item: Solution) -> tuple[bool, bool, float]:
        worst = max((p.amount for p in item.problems), default=0.0)
        return not item.ok, item.q is None, worst

    return min(found, key=weight)


def explain(
    xyz: tuple[float, float, float] | list[float] | np.ndarray, *, pitch: float, roll: float, cfg: AppConfig
) -> NoSolution | None:
    """Błąd z przyczyną albo None, gdy cel ma rozwiązanie."""
    best = closest(solutions(xyz, pitch=pitch, roll=roll, cfg=cfg))
    return None if best.ok else NoSolution(best.problems)


def margins(q: tuple[float, ...] | list[float], cfg: AppConfig) -> np.ndarray:
    """Zapas pięciu osi ramienia: 1 w środku zakresu, 0 na limicie, ujemny poza limitem."""
    low, high = np.array([(j.min_deg, j.max_deg) for j in cfg.joints[:5]], float).T
    v = np.asarray(q, float)[:5]
    return 2 * np.minimum(v - low, high - v) / (high - low)


@dataclass(frozen=True)
class Mobility:
    """Ruch TCP przy stałym pochyleniu narzędzia. Nadgarstek wyrównuje ruch barku i łokcia."""

    directions: np.ndarray  # wiersze: kierunki jednostkowe od najłatwiejszego
    gains: np.ndarray  # przesunięcie TCP na 1° wypadkowego ruchu osi [mm]
    state: str  # dobrze, ostrzeżenie albo osobliwość
    reason: str

    @property
    def worst(self) -> float:
        return float(self.gains[-1])


# Progi na 1° ruchu osi, założenia projektu. Przy 1 mm łokieć jest zgięty o około 39°, przy 0,25 mm o 10°.
WARN_MM, STOP_MM = 1.0, 0.25


def jacobian(q: tuple[float, ...] | list[float], cfg: AppConfig) -> np.ndarray:
    """Przesunięcie TCP [mm/°] od podstawy, barku i łokcia przy stałym pochyleniu. Kolumny to osie serw."""
    k = cfg.kinematics
    _, side, up = cfg.tool.offset
    yaw, turn = math.radians(q[0] - 90), math.radians(q[4] - 90)
    a = math.radians((q[1] - k.shoulder_zero_deg) * k.shoulder_sign)
    b = a + math.radians((q[2] - k.elbow_zero_deg) * k.elbow_sign)
    p = b + math.radians((q[3] - k.wrist_zero_deg) * k.wrist_sign)
    side, up = side * math.cos(turn) - up * math.sin(turn), side * math.sin(turn) + up * math.cos(turn)
    r = k.l1_mm * math.cos(a) + k.l2_mm * math.cos(b) + k.l_tool_mm * math.cos(p) - up * math.sin(p)
    radial = np.array([math.cos(yaw), math.sin(yaw), 0])
    left = np.array([-math.sin(yaw), math.cos(yaw), 0])
    vertical = np.array([0.0, 0.0, 1.0])
    upper = k.l1_mm * (math.cos(a) * vertical - math.sin(a) * radial)
    lower = k.l2_mm * (math.cos(b) * vertical - math.sin(b) * radial)
    columns = (r * left - side * radial, k.shoulder_sign * (upper + lower), k.elbow_sign * lower)
    return np.radians(np.column_stack(columns))


def mobility(q: tuple[float, ...] | list[float], cfg: AppConfig) -> Mobility:
    """Rozkład SVD jakobianu. Najmniejsza wartość opisuje kierunek najtrudniejszy do wykonania."""
    j = jacobian(q, cfg)
    u, gains, _ = np.linalg.svd(j)
    k = cfg.kinematics
    bend = abs((q[2] - k.elbow_zero_deg) * k.elbow_sign)
    if gains[-1] >= WARN_MM:
        return Mobility(u.T, gains, "dobrze", "")
    turning = float(np.linalg.norm(j[:, 0]))
    reason = "TCP blisko osi podstawy" if turning < 1.5 * WARN_MM else f"łokieć prawie wyprostowany, {bend:.0f}°"
    return Mobility(u.T, gains, "osobliwość" if gains[-1] < STOP_MM else "ostrzeżenie", reason)

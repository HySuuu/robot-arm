"""Wyznaczanie TCP metodą jednego punktu: ta sama końcówka dotyka nieruchomego punktu w wielu pozach.

Dla każdej pozy R·t + w = c, gdzie w to oś nadgarstka, R osie narzędzia, t szukane przesunięcie TCP,
a c nieznany punkt. Układ jest liniowy, więc najmniejsze kwadraty mają jedno rozwiązanie. Wymiary w mm.
"""

import csv
from dataclasses import dataclass, replace
from datetime import date
import math
from pathlib import Path

import numpy as np

from host.config.tools import ToolCalibration, document, matrix, parse
from host.ik import forward_kinematics_from_servos
from host.simulation.assembly import rotation

MINIMUM = 6  # pozy, po których błąd da się jeszcze ocenić
AMPLIFY = 3.0  # dopuszczalne wzmocnienie błędu dotknięcia
FIELDS = ["podstawa", "bark", "lokiec", "nadgarstek", "obrot"]


def flange(q, cfg):
    """Oś nadgarstka i osie narzędzia w układzie podstawy."""
    pose = forward_kinematics_from_servos(q, cfg.kinematics)
    base = rotation(2, q[0] - 90)
    axes = base @ rotation(1, -pose.gripper_pitch_deg) @ rotation(0, q[4] - 90)
    return base @ [pose.wrist[0], 0, pose.wrist[1]], axes


@dataclass(frozen=True)
class Fit:
    offset: tuple  # TCP w osiach narzędzia
    point: tuple  # wyznaczone położenie dotykanego punktu
    errors: tuple  # odległość TCP od punktu w każdej pozie
    std: tuple  # niepewność standardowa przesunięcia
    amplification: float

    @property
    def rms(self):
        return float(np.sqrt(np.mean(np.square(self.errors))))


def solve(poses, cfg):
    """Fit z listy kątów serw. Zbyt mało lub zbyt podobne pozy zgłaszają ValueError."""
    if len(poses) < MINIMUM:
        raise ValueError(f"Potrzebne co najmniej {MINIMUM} pozy, podano {len(poses)}")
    for i, q in enumerate(poses, 1):
        if len(q) < 5 or not all(
            math.isfinite(v) and j.min_deg <= v <= j.max_deg for v, j in zip(q, cfg.joints)
        ):
            raise ValueError(f"Poza {i}: kąty poza limitami osi")
    frames = [flange(q, cfg) for q in poses]
    a = np.concatenate([np.hstack([axes, -np.eye(3)]) for _, axes in frames])
    b = -np.concatenate([wrist for wrist, _ in frames])
    # Wzmocnienie mówi, ile razy błąd dotknięcia przechodzi na najgorszy kierunek TCP.
    values = np.linalg.svd(a, compute_uv=False)
    if values[-1] < 1e-6 * values[0]:
        raise ValueError("Pozy są zbyt podobne. Zmień pochylenie i obrót osi 5")
    inverse = np.linalg.inv(a.T @ a)
    amplification = float(np.sqrt(np.linalg.eigvalsh(inverse[:3, :3])[-1]))
    if amplification > AMPLIFY:
        raise ValueError(
            f"Pozy są zbyt podobne, błąd TCP byłby {amplification:.0f} razy większy od błędu dotknięcia. "
            "Zmień pochylenie i obrót osi 5"
        )
    x = np.linalg.lstsq(a, b, rcond=None)[0]
    rest = (a @ x - b).reshape(-1, 3)
    spread = float((rest**2).sum() / (rest.size - 6))
    return Fit(
        tuple(map(float, x[:3])),
        tuple(map(float, x[3:])),
        tuple(map(float, np.linalg.norm(rest, axis=1))),
        tuple(map(float, np.sqrt(np.diag(inverse)[:3] * spread))),
        amplification,
    )


def calibrated(tool, fit, today=None):
    """Kolejna wersja profilu z wyznaczonym TCP."""
    result = replace(
        tool,
        revision=tool.revision + 1,
        tcp=matrix(tuple(round(v, 3) for v in fit.offset)),
        calibration=ToolCalibration(
            (today or date.today()).isoformat(),
            len(fit.errors),
            round(fit.rms, 4),
            round(max(fit.errors), 4),
            tuple(round(v, 4) for v in fit.std),
        ),
    )
    return parse(document(result))


def read(path):
    """Arkusz z kątami zadanymi osi 1–5 w stopniach, jedna poza w wierszu."""
    table = csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines(), delimiter=";")
    if [n.strip() for n in table.fieldnames or []][:5] != FIELDS:
        raise ValueError("Pierwszy wiersz arkusza musi zawierać " + ";".join(FIELDS))
    result = []
    for line, row in enumerate(table, 2):
        cells = [(row[key] or "").strip().replace(",", ".") for key in FIELDS]
        if not any(cells):
            continue
        try:
            result.append([float(v) for v in cells] + [90.0])
        except ValueError:
            raise ValueError(f"Wiersz {line}: wymagane pięć kątów") from None
    return result


def rows(tool, fit=None):
    """Parametry profilu i błędy kalibracji: nazwa, wartość, jednostka."""
    x, y, z = tool.offset
    result = [
        ("narzędzie", tool.name, ""),
        ("identyfikator", tool.id, ""),
        ("wersja", tool.revision, ""),
        ("skrót profilu", tool.fingerprint, ""),
        ("TCP X", x, "mm"),
        ("TCP Y", y, "mm"),
        ("TCP Z", z, "mm"),
        ("rozwarcie od", tool.opening_mm[0], "mm"),
        ("rozwarcie do", tool.opening_mm[1], "mm"),
        ("serwo", tool.servo_model, "limity zmierzone" if tool.servo_calibrated else "limity niezmierzone"),
        ("dopuszczalny ładunek", tool.max_load_g or "nie określono", "g" if tool.max_load_g else ""),
    ]
    if mass := tool.mass:
        result += [("masa", mass.mass_g, "g")]
        result += [(f"środek masy {axis}", v, "mm") for axis, v in zip("XYZ", mass.com_mm)]
        names = "XX", "YY", "ZZ", "XY", "XZ", "YZ"
        result += [(f"bezwładność {n}", v, "g·mm²") for n, v in zip(names, mass.inertia_g_mm2)]
    else:
        result.append(("masa", "model z plików STL, bez ważenia", ""))
    if made := tool.calibration:
        result += [
            ("data kalibracji TCP", made.date, ""),
            ("liczba póz", made.points, ""),
            ("błąd RMS", made.rms_mm, "mm"),
            ("błąd największy", made.max_mm, "mm"),
        ]
        result += [(f"niepewność TCP {axis}", v, "mm") for axis, v in zip("XYZ", made.std_mm)]
    else:
        result.append(("kalibracja TCP", "nie wykonano, wymiar z projektu", ""))
    if fit:
        result += [(f"błąd pozy {i}", round(v, 3), "mm") for i, v in enumerate(fit.errors, 1)]
    return result


def table(tool, fit=None):
    """Arkusz CSV z tymi samymi danymi."""
    lines = ["parametr;wartosc;jednostka"]
    lines += [f"{name};{value};{unit}" for name, value, unit in rows(tool, fit)]
    return "\n".join(lines) + "\n"

"""Para sprężyn naciągowych barku: siła, moment i kąt, przy którym moment zmienia znak.

Kąt barku w stopniach od poziomu. Dodatni moment unosi ramię. Zaczepy podano względem osi barku.
"""

import numpy as np

from host.config.models import SpringConfig, SpringsConfig

SIDE_MM = 66.0  # odległość sprężyny od płaszczyzny ramienia
NCM = 98.0665  # N·mm w 1 kgf·cm


def hooks(degrees, arm, bracket):
    """Położenie zaczepu na ramieniu i wektor do zaczepu na wsporniku [mm], ostatni wymiar X, Z."""
    a = np.radians(degrees)
    along, across = np.asarray(arm, float).T
    x = along * np.cos(a) - across * np.sin(a)
    z = along * np.sin(a) + across * np.cos(a)
    point = np.stack(np.broadcast_arrays(x, z), -1)
    return point, np.asarray(bracket, float) - point


def tension(length, free, force, rate):
    """Siła [N]. Poniżej długości swobodnej zwoje są zamknięte, a zaczep luźny."""
    stretch = np.asarray(length) - free
    return np.where(stretch > 0, force + rate * stretch, 0.0)


def pull(degrees, spring: SpringConfig):
    """Długość [mm], siła [N] i wektor siły na ramieniu [N] jednej sprężyny."""
    _, line = hooks(degrees, spring.arm_mm, spring.bracket_mm)
    length = np.hypot(line[..., 0], line[..., 1])
    force = tension(length, spring.free_mm, spring.force_n, spring.rate_n_mm)
    return length, force, line * (force / length)[..., None]


def moment(degrees, spring: SpringConfig):
    """Moment jednej sprężyny [kgf·cm] z iloczynu wektorowego r × F."""
    point, _ = hooks(degrees, spring.arm_mm, spring.bracket_mm)
    vector = pull(degrees, spring)[2]
    return (point[..., 0] * vector[..., 1] - point[..., 1] * vector[..., 0]) / NCM


def pair_moment(degrees, pair: SpringsConfig):
    return moment(degrees, pair.a) + moment(degrees, pair.b)


def twist(degrees, pair: SpringsConfig):
    """Moment boczny [kgf·cm] z różnicy sił A i B. Obciąża ramię i łożysko, nie serwo."""
    difference = pull(degrees, pair.a)[2] - pull(degrees, pair.b)[2]
    return SIDE_MM * np.hypot(difference[..., 0], difference[..., 1]) / NCM


def dead_centre(arm, bracket):
    """Kąt, przy którym sprężyna przechodzi przez oś barku. Nie zależy od siły."""
    arm, bracket = np.asarray(arm, float), np.asarray(bracket, float)
    return np.degrees(
        np.arctan2(bracket[..., 1], bracket[..., 0]) - np.arctan2(arm[..., 1], arm[..., 0])
    )


def turning(total, first, second):
    """Kąt zmiany znaku sumy momentów, szukany między martwymi punktami obu sprężyn."""
    low, high = np.minimum(first, second), np.maximum(first, second)
    for _ in range(40):
        middle = (low + high) / 2
        lifts = total(middle) > 0
        low, high = np.where(lifts, middle, low), np.where(lifts, high, middle)
    return (low + high) / 2


def turning_angle(pair: SpringsConfig):
    return float(
        turning(
            lambda angle: pair_moment(angle, pair),
            dead_centre(pair.a.arm_mm, pair.a.bracket_mm),
            dead_centre(pair.b.arm_mm, pair.b.bracket_mm),
        )
    )

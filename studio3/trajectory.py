"""Offline movement constraints in degrees and seconds. No serial I/O."""

from math import ceil, isfinite

import numpy as np


def check_pose(cfg, q):
    if len(q) != 6 or any(
        isinstance(x, bool) or not isfinite(x) or not j.min_deg <= x <= j.max_deg
        for j, x in zip(cfg.joints, q)
    ):
        raise ValueError("Pozycja poza zakresem osi")


def limits(cfg):
    v = np.asarray(cfg.firmware.max_speed_deg_s)
    ramp = cfg.kinematics.simulation_ramp_s
    return v, v / ramp, 4 * v / ramp**2


def segment(cfg, start, end, seconds=0, step=0.04):
    """Quintic smoothstep. Exact derivative maxima 15/8, 10/sqrt(3), 60."""
    check_pose(cfg, start)
    check_pose(cfg, end)
    delta = np.subtract(end, start)
    v, a, j = limits(cfg)
    d = np.abs(delta)
    duration = max(
        seconds, max(1.875 * d / v), max(np.sqrt(10 / np.sqrt(3) * d / a)), max(np.cbrt(60 * d / j))
    )
    n = max(1, ceil(duration / step))
    if n > 15000:
        raise ValueError("Zbyt długi odcinek")
    for k in range(1, n + 1):
        t = k / n
        u = t**3 * (10 + t * (-15 + 6 * t))
        yield list(end) if k == n else (start + delta * u).tolist(), step


def keyframes(cfg, start, rows, times):
    for goal, dt in zip(rows, times, strict=True):
        yield from segment(cfg, start, goal, dt)
        start = goal


def slowdown(values, dt, cfg):
    """Ile razy trzeba wydłużyć czas, żeby próbki od postoju do postoju spełniały limity osi.

    Odstęp dt[i] dzieli próbki i oraz i + 1. Ostatni nie ma następnej próbki.
    """
    intervals = np.pad(np.asarray(dt, float)[:-1], (2, 2), constant_values=0.04)
    values = np.pad(np.asarray(values, float), ((2, 2), (0, 0)), mode="edge")
    scale = 1.0
    for order, bound in enumerate(limits(cfg), 1):
        values = np.diff(values, axis=0) / intervals[:, None]
        scale = max(scale, float(np.max(np.abs(values) / bound)) ** (1 / order))
        intervals = (intervals[:-1] + intervals[1:]) / 2
    return scale


def prepare(cfg, start, stream):
    """Retain sample indices. Scale all time intervals together, including stops."""
    check_pose(cfg, start)
    frames = []
    for q, dt, *_ in stream:
        if len(frames) >= 60000 or not isfinite(dt) or not 0 <= dt <= 600:
            raise ValueError("Nieprawidłowy czas lub ponad 60 000 próbek")
        check_pose(cfg, q)
        frames.append((list(q), max(0.001, float(dt))))
    if not frames:
        return [], []
    first = frames[0][0]
    approach = list(segment(cfg, start, first)) if list(start) != first else []
    if approach:
        approach = [(list(start), 0.04), *approach[:-1]]
    count = len(approach)
    frames = approach + frames
    # The interval at index i is held before sample i+1. Pad at rest on both ends.
    dt = np.array([dt for _, dt in frames])
    scale = slowdown([q for q, _ in frames], dt, cfg)
    if sum(dt) * scale > 86400:
        raise ValueError("Czas ruchu przekracza dobę")
    timed = [(q, seconds * scale) for q, seconds in frames]
    return timed[:count], timed[count:]

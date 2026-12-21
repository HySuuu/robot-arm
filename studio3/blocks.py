"""Small bounded interpreter. No Python expressions or hardware commands."""

from dataclasses import fields, replace
from math import ceil, isfinite

from host.motion.mapping import gripper_mm_to_deg

from .trajectory import check_pose, segment

OPS = [
    "Startowa",
    "Otwórz",
    "Zamknij",
    "Pozycja",
    "Oś",
    "Czekaj",
    "Ustaw",
    "Dodaj",
    "Jeśli ≥",
    "Powtórz",
    "Koniec",
    "Nagranie",
]
DT = 0.04


def profile(cfg, ranges):
    changes = {}
    for f, (a, b) in zip(fields(cfg.mapping), ranges, strict=True):
        if not isfinite(a) or not isfinite(b) or a >= b:
            raise ValueError("Początek zakresu musi być mniejszy od końca")
        changes[f.name] = replace(getattr(cfg.mapping, f.name), src=(a, b))
    return replace(cfg, mapping=replace(cfg.mapping, **changes))


def smooth(track):
    # Symmetric binomial filter with fixed endpoints.
    out = list(track)
    for i in range(1, len(track) - 1):
        out[i] = [
            sum(w * track[min(len(track) - 1, max(0, i + k - 2))][j] for k, w in enumerate((1, 4, 6, 4, 1)))
            / 16
            for j in range(6)
        ]
    return out


def compile_blocks(cfg, start, rows, track):
    if not rows or len(rows) > 500:
        raise ValueError("Wymagane 1–500 bloków")
    stack = []
    ends = {}
    for i, (op, _args) in enumerate(rows):
        if op not in OPS:
            raise ValueError("Nieznany blok")
        if op in ("Jeśli ≥", "Powtórz"):
            stack.append(i)
        if op == "Koniec":
            if not stack:
                raise ValueError(f"Zbędny koniec w wierszu {i + 1}")
            ends[stack.pop()] = i
    if stack:
        raise ValueError("Brak bloku Koniec")
    env = {}
    loops = {}
    frames = []
    q = list(start)

    def value(x):
        v = env[x] if x in env else float(x)
        if not isfinite(v) or abs(v) > 1e6:
            raise ValueError("Liczba poza zakresem")
        return v

    def move(goal, n):
        nonlocal q
        if len(goal) != 6 or not all(isfinite(x) for x in goal) or list(goal) != cfg.clamp_angles(list(goal)):
            raise ValueError("Sprawdź zakresy osi")
        if n < 1 or n + len(frames) > 15000:
            raise ValueError("Limit czasu programu (10 min)")
        if goal == q:
            frames.extend([(list(q), DT)] * n)
        else:
            frames.extend(segment(cfg, q, goal, n * DT))
        if len(frames) > 15000:
            raise ValueError("Limit czasu programu (10 min)")
        q = list(goal)

    pc = 0
    for _ in range(10000):
        if pc >= len(rows):
            return frames
        op, args = rows[pc]
        a = args.split()
        try:
            if op in ("Ustaw", "Dodaj", "Jeśli ≥"):
                name, x = a
                if not name.isidentifier():
                    raise ValueError("Nieprawidłowa nazwa")
                v = value(x)
                if op == "Jeśli ≥":
                    if env[name] < v:
                        pc = ends[pc]
                elif op == "Ustaw":
                    env[name] = v
                else:
                    env[name] += v
            elif op == "Powtórz":
                count = value(a[0])
                if not count.is_integer() or not 0 <= count <= 100:
                    raise ValueError("Liczba powtórzeń 0–100")
                if count:
                    loops[ends[pc]] = [pc, count]
                else:
                    pc = ends[pc]
            elif op == "Koniec":
                if pc in loops:
                    loops[pc][1] -= 1
                    if loops[pc][1]:
                        pc = loops[pc][0]
                    else:
                        del loops[pc]
            elif op == "Nagranie":
                clip = track.get(args) if isinstance(track, dict) else track
                if not clip:
                    raise ValueError("Brak nagrania")
                move(clip[0], 15)
                for pose in clip[1:]:
                    if len(frames) >= 15000:
                        raise ValueError("Limit czasu programu (10 min)")
                    check_pose(cfg, pose)
                    q = list(pose)
                    frames.append((q, DT))
            elif op == "Czekaj":
                move(q, ceil(value(a[0]) / 40))
            else:
                target = q.copy()
                if op == "Startowa":
                    target = cfg.rest_angles
                elif op == "Pozycja":
                    target = list(map(value, a))
                elif op == "Oś":
                    axis, x = a
                    if not 1 <= int(axis) <= 6:
                        raise ValueError("Numer osi 1–6")
                    target[int(axis) - 1] = value(x)
                else:
                    g = cfg.gripper
                    target[-1] = gripper_mm_to_deg(g.open_mm if op == "Otwórz" else g.close_mm, gripper_cfg=g)
                    target = cfg.clamp_angles(target)
                move(target, 15)
        except (ValueError, KeyError, IndexError, OverflowError) as e:
            raise ValueError(f"Blok {pc + 1} ({op}) • {e}") from e
        pc += 1
    raise ValueError("Limit 10 000 instrukcji")

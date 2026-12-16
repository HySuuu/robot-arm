"""Generuje syntetyczne nagranie dłoni ``tests/data/przyklad_dlon.npy`` do trybu ``--replay``.

To NIE jest prawdziwe nagranie z kamery – trajektoria jest wyliczona, aby demo i testy
działały bez kamery i bez modelu MediaPipe. Kształt: (N, 21, 3), współrzędne jak w MediaPipe
(x, y w [0, 1] względem kadru, y rośnie w dół).

Scenariusz (ok. 6 s przy 30 FPS): ruch w prawo i w górę, zbliżenie do kamery, pochylenie
i obrót dłoni, zaciśnięcie pięści (zamknięcie chwytaka), powrót i otwarcie dłoni.

Użycie:
    python tools/generate_sample_npy.py
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "tests" / "data" / "przyklad_dlon.npy"

# Palce: (MCP, PIP, DIP, TIP) i kierunek bazowy względem osi dłoni (w stopniach)
FINGERS = (
    ((5, 6, 7, 8), -12.0),
    ((9, 10, 11, 12), 0.0),
    ((13, 14, 15, 16), 10.0),
    ((17, 18, 19, 20), 20.0),
)


def _rot(v: np.ndarray, deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]], dtype=np.float64)


def make_hand(
    wrist_xy: tuple[float, float],
    scale: float,
    pitch_deg: float,
    roll_deg: float,
    closed: float,
) -> np.ndarray:
    """Buduje 21 punktów dłoni. ``closed`` w [0, 1]: 0 = otwarta, 1 = pięść."""
    lm = np.zeros((21, 3), dtype=np.float64)
    w = np.array(wrist_xy, dtype=np.float64)
    lm[0, :2] = w

    up = _rot(np.array([0.0, -1.0]), pitch_deg)  # oś dłoni 0 -> 9
    side = _rot(np.array([1.0, 0.0]), pitch_deg + roll_deg)  # linia knykci 5 -> 17

    knuckle_center = w + up * scale
    offsets = (-0.45, -0.15, 0.15, 0.42)
    for ((mcp, pip, dip, tip), spread), off in zip(FINGERS, offsets):
        base = knuckle_center + side * (off * scale)
        if mcp == 9:
            base = knuckle_center
        lm[mcp, :2] = base
        direction = _rot(up, spread)
        seg = 0.38 * scale
        # Zgięcie: kolejne człony odchylają się w stronę nadgarstka
        bend = 165.0 * closed
        p = base
        for k, idx in enumerate((pip, dip, tip)):
            direction = _rot(direction, bend / 3.0 if k > 0 or closed > 0 else 0.0)
            p = p + direction * seg
            lm[idx, :2] = p

    # Kciuk
    thumb_dir = _rot(up, -55.0)
    p = w + side * (-0.25 * scale)
    for idx in (1, 2, 3, 4):
        p = p + thumb_dir * (0.3 * scale)
        thumb_dir = _rot(thumb_dir, 25.0 * closed)
        lm[idx, :2] = p

    lm[:, 2] = -0.02 * scale  # płaska głębia (nieużywana w mapowaniu)
    return lm.astype(np.float32)


def generate(n_frames: int = 180) -> np.ndarray:
    frames = []
    for i in range(n_frames):
        t = i / (n_frames - 1)
        ease = 0.5 - 0.5 * math.cos(2.0 * math.pi * t)  # 0 -> 1 -> 0
        x = 0.40 + 0.20 * math.sin(2.0 * math.pi * t)
        y = 0.65 - 0.25 * ease
        scale = 0.12 + 0.07 * ease
        pitch = 20.0 * math.sin(4.0 * math.pi * t)
        roll = 35.0 * math.sin(2.0 * math.pi * t)
        closed = 1.0 if 0.40 <= t <= 0.70 else 0.0
        frames.append(make_hand((x, y), scale, pitch, roll, closed))
    return np.stack(frames, axis=0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--frames", type=int, default=180)
    args = parser.parse_args()

    arr = generate(args.frames)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.out, arr)
    print(f"Zapisano {arr.shape[0]} klatek do {args.out} (kształt {arr.shape}).")


if __name__ == "__main__":
    main()

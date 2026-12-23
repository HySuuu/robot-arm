"""Porównanie sterowników kamery: tryb, FPS i odstępy między klatkami. Nie łączy się z Uno."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from host.config import load_config
from host.vision.camera import _configure, camera_mode

BACKENDS = dict(dshow="CAP_DSHOW", msmf="CAP_MSMF", v4l2="CAP_V4L2", auto="CAP_ANY")


def measure(cv2, cfg, index, name, frames, warmup=10, clock=perf_counter_ns):
    """Mierzy jeden sterownik. Błąd trafia do wyniku i nie przerywa porównania."""
    start = clock()
    cap = cv2.VideoCapture(index, getattr(cv2, BACKENDS[name]))
    try:
        if not cap.isOpened():
            return dict(backend=name, error="nie otwarto kamery")
        _configure(cv2, cap, cfg)
        times, same, last = [], 0, None
        for i in range(warmup + frames):
            ok, img = cap.read()
            now = clock()
            if not ok:
                return dict(backend=name, error=f"brak klatki {i + 1}")
            if i == 0:
                first = now
            if i >= warmup:
                times.append(now)
                same += last is not None and np.array_equal(last, img)
            last = img.copy()
        mode = camera_mode(cv2, cap, cfg)
    finally:
        cap.release()
    gaps = np.diff(times) / 1e6
    p50, p95 = np.percentile(gaps, [50, 95])
    return dict(
        backend=name,
        mode=str(mode),
        size=[int(img.shape[1]), int(img.shape[0])],
        rejected=list(mode.rejected),
        first_frame_ms=(first - start) / 1e6,
        fps=1000 / float(gaps.mean()),
        gap_p50_ms=float(p50),
        gap_p95_ms=float(p95),
        repeated=int(same),
        n=len(gaps),
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--camera", type=int)
    p.add_argument("--frames", type=int, default=300)
    p.add_argument("--backends", nargs="+", choices=BACKENDS)
    p.add_argument("--json", type=Path, help="zapisz wynik")
    args = p.parse_args(argv)
    if args.frames < 30:
        p.error("Podaj co najmniej 30 klatek.")
    import cv2

    cfg = load_config()
    index = cfg.camera.index if args.camera is None else args.camera
    names = args.backends or (["dshow", "msmf"] if sys.platform == "win32" else ["auto"])
    rows = [measure(cv2, cfg, index, name, args.frames) for name in names]
    for r in rows:
        if "error" in r:
            print(f"{r['backend']}: {r['error']}")
            continue
        print(
            f"{r['backend']}: {r['mode']}\n  klatka {r['size'][0]}×{r['size'][1]}, {r['fps']:.1f} FPS zmierzone, "
            f"odstęp p50 {r['gap_p50_ms']:.1f} ms, p95 {r['gap_p95_ms']:.1f} ms, "
            f"pierwsza klatka po {r['first_frame_ms']:.0f} ms, powtórzone {r['repeated']}, n={r['n']}"
        )
    if args.json:
        args.json.write_text(
            json.dumps(dict(camera=index, results=rows), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if any("error" not in r for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

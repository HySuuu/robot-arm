"""Porównuje filtry kątów na tym samym sygnale: drżenie w spoczynku, opóźnienie i błąd w ruchu.

Bez argumentu używa sygnału o znanym przebiegu. Nagranie NPZ podaje drżenie i opóźnienie
względem sygnału surowego, bo prawdziwy ruch dłoni nie jest znany.
"""

import argparse
import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

from host.config import load_config
from host.motion.filters import smoother
from host.motion.processing import LandmarkProcessor
from host.runtime.recording import read_recording

FPS = 30
NAMES = {"ema": "EMA", "one_euro": "One Euro", "kalman": "Kalman"}
GRID = {
    "ema": [dict(ema_alpha=a) for a in np.linspace(0.05, 0.95, 37).tolist()],
    "one_euro": [dict(min_cutoff_hz=c, beta=b)
                 for c in np.geomspace(0.1, 8, 24).tolist() for b in (0.0, 0.005, 0.01, 0.02, 0.05, 0.1)],
    "kalman": [dict(kalman_noise_deg=1.0, kalman_accel_deg_s2=a) for a in np.geomspace(5, 20000, 40).tolist()],
}  # fmt: skip


def smooth(t):
    t = np.clip(t, 0, 1)
    return t**3 * (10 + t * (-15 + 6 * t))


def motion(kind, times):
    """Przebieg wzorcowy: 2 s spoczynku, przejazd o 60° i spoczynek. „wolny” trwa 3 s, „szybki” 0,5 s."""
    return 60 + 60 * smooth((times - 2) / (3.0 if kind == "wolny" else 0.5))


def signal(kind, noise_deg, seed, seconds=8.0):
    """Czasy z wahaniem odstępu klatek, przebieg wzorcowy i pomiar z szumem."""
    rng = np.random.default_rng(seed)
    steps = np.clip(rng.normal(1 / FPS, 0.004, round(seconds * FPS)), 0.015, 0.08)
    times = np.cumsum(steps)
    truth = motion(kind, times)
    return times, truth, truth + rng.normal(0, noise_deg, len(times))


def apply(cfg, times, values):
    f = smoother(cfg)
    dts = np.diff(times, prepend=times[0] - 1 / FPS)
    ema = cfg.kind == "ema"
    return np.array([f.update([v]) if ema else f.update([v], d) for v, d in zip(values, dts)])[:, 0]


def lag(times, reference, output, longest=0.8):
    """Opóźnienie [ms], przy którym wynik najlepiej pasuje do sygnału odniesienia."""
    shifts = np.arange(0, longest, 0.002)
    errors = [
        np.mean((np.interp(times - s, times, reference) - output)[times > times[0] + longest] ** 2)
        for s in shifts
    ]
    return float(shifts[int(np.argmin(errors))] * 1000)


def score(cfg, noise_deg, seeds=6):
    """Drżenie w spoczynku, opóźnienie i błąd maksymalny w przejeździe wolnym i szybkim."""
    rest, rows = [], {}
    for kind in ("wolny", "szybki"):
        lags, worst = [], []
        for seed in range(seeds):
            times, truth, noisy = signal(kind, noise_deg, seed)
            out = apply(cfg, times, noisy)
            rest.append(np.std((out - truth)[(times > 1) & (times < 2)]))
            lags.append(lag(times, truth, out))
            worst.append(np.max(np.abs(out - truth)[times > 1]))
        rows[f"opoznienie_{kind}_ms"] = float(np.mean(lags))
        rows[f"blad_{kind}_deg"] = float(np.mean(worst))
    return dict(drzenie_deg=float(np.mean(rest)), **rows)


def fitted(kind, noise_deg, target_deg, base):
    """Ustawienia o drżeniu nie większym niż target_deg i najmniejszym opóźnieniu. Uczciwe porównanie filtrów."""
    best = None
    for options in GRID[kind]:
        cfg = replace(base, kind=kind, **options)
        row = score(cfg, noise_deg, seeds=3)
        if row["drzenie_deg"] <= target_deg:
            cost = row["opoznienie_wolny_ms"] + row["opoznienie_szybki_ms"]
            if best is None or cost < best[0]:
                best = cost, cfg, options
    return best and best[1:]


def recorded(path, cfg):
    """Drżenie i opóźnienie każdego filtra na kątach z nagrania dłoni. Osie 0–4."""
    frames, times, _ = read_recording(path)
    if times is None:
        times = np.arange(len(frames)) / cfg.camera.fps
    if len(frames) < 60 or times[-1] <= times[0]:
        raise ValueError("Nagranie musi mieć co najmniej 60 klatek z rosnącym czasem")
    processor = LandmarkProcessor(cfg, use_filter=False)
    raw = np.array([processor.process(f).raw_angles[:5] for f in frames])
    jitter = lambda data: float(np.mean(np.std(np.diff(data, 2, axis=0), axis=0)) / 6**0.5)  # noqa: E731
    yield "surowy", dict(drzenie_deg=jitter(raw), opoznienie_ms=0.0)
    for kind, name in NAMES.items():
        options = replace(cfg.filter, kind=kind)
        out = np.column_stack([apply(options, times, raw[:, i]) for i in range(5)])
        moving = [i for i in range(5) if np.ptp(raw[:, i]) > 5]
        late = float(np.mean([lag(times, raw[:, i], out[:, i]) for i in moving])) if moving else float("nan")
        yield name, dict(drzenie_deg=jitter(out), opoznienie_ms=late)


def table(rows):
    heads = list(rows[0])
    text = [[f"{v:.2f}" if isinstance(v, float) else str(v) for v in row.values()] for row in rows]
    width = [max(len(h), *(len(t[i]) for t in text)) for i, h in enumerate(heads)]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(line, width)) for line in [heads, *text])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("recording", nargs="?", type=Path, help="Nagranie dłoni NPZ lub NPY")
    parser.add_argument(
        "--noise", type=float, default=1.0, help="Odchylenie szumu kąta [°] w sygnale wzorcowym"
    )
    parser.add_argument(
        "--jitter", type=float, default=0.4, help="Dopuszczalne drżenie po filtrze [°] przy strojeniu"
    )
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args(argv)
    if not 0 < args.noise <= 20 or not 0 < args.jitter:
        parser.error("Szum od 0 do 20°, drżenie dodatnie.")
    cfg = load_config()
    try:
        if args.recording:
            rows = [dict(filtr=name, **row) for name, row in recorded(args.recording, cfg)]
        else:
            rows = []
            for kind, name in NAMES.items():
                rows.append(
                    dict(
                        filtr=name,
                        ustawienia="z config.yaml",
                        **score(replace(cfg.filter, kind=kind), args.noise),
                    )
                )
                if found := fitted(kind, args.noise, args.jitter, cfg.filter):
                    text = " ".join(f"{k}={v:.3g}" for k, v in found[1].items())
                    rows.append(dict(filtr=name, ustawienia=text, **score(found[0], args.noise)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(table(rows))
    if args.csv:
        with args.csv.open("w", encoding="utf-8-sig", newline="") as file:
            out = csv.DictWriter(file, rows[0], delimiter=";")
            out.writeheader()
            out.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

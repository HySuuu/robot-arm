"""Kontrola demonstracji offline z opcjonalnym zapisem ostatniego widoku."""

import argparse

import cv2
import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, draw_model, risks
from host.simulation.collision import box_contacts, checkpoints
from host.simulation.tower import Lift, feeder, layer_limit, slot
from host.stand import HALF
from tools.load_budget import budget, shoulder_load, springs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--png", help="Plik PNG z widokiem wieży")
    parser.add_argument(
        "--layers", type=int, default=3, help="Liczba warstw, najwyżej tyle, ile obejmuje ramię"
    )
    args = parser.parse_args()
    cfg = load_config()
    most = layer_limit(cfg)
    if not 1 <= args.layers <= most:
        parser.error(f"Zasięg ramienia pozwala na 1–{most} warstw.")
    previous = None
    scenarios = [budget(f)[1] for f in (0.50, 0.65, 0.80, None)]
    peaks = np.zeros((4, 2))
    lengths = []
    placed = []
    count = 0
    seconds = 0
    for i in range(3 * args.layers):
        target = slot(i, cfg.block)
        if target.obstacle().mesh()[:, :, 0].min() <= HALF:
            raise RuntimeError("Klocek nad płytą podstawy")
        lift = Lift(cfg, feeder(cfg.block), target, previous, placed.copy())
        for t, _ in checkpoints(lift.rows):
            angles, brick = lift.frame(t)
            parts = assembly(angles, cfg)[0]
            pitches = [
                np.degrees(np.arctan2(m[2, 0], parts.frames[0][:, 0] @ m[:, 0])) for _, m in parts.frames[1]
            ]
            lengths.append(springs(pitches[0], cfg.springs)[0])
            peaks = np.maximum(peaks, np.abs([shoulder_load(s, pitches, cfg.springs) for s in scenarios]))
            pairs = risks(parts, placed, brick.box) + box_contacts(parts, brick.box, "klocek", pads=True)
            if pairs:
                raise RuntimeError(f"Klocek {i + 1}, {t:.2f} s, ryzyko {pairs}")
            count += 1
        if not lift.success():
            raise RuntimeError(f"Nieudana próba {i + 1}")
        reserve = lift.stability(placed)
        if reserve <= 0:
            raise RuntimeError(f"Niestabilna warstwa przy klocku {i + 1}")
        print(f"Klocek {i + 1}, margines {reserve:.2f} mm, kontakty z podłożem {lift.sim.brick.impacts}")
        seconds += lift.duration
        previous = lift.rows[-1]
        placed.append(target.obstacle())
    print(f"Rozstaw zaczepów {min(lengths):.2f}–{max(lengths):.2f} mm")
    for f, (raw, net) in zip(("50%", "65%", "80%", "Ustawienia druku"), peaks):
        print(f"{f}: bark bez sprężyn {raw:.2f}, z parą {net:.2f} kgf·cm (statyka, klocek stale)")
    if args.png:
        image, _ = draw_model(
            angles, cfg, azimuth=14, elevation=28, zoom=1.48, prop=brick, objects=placed[:-1]
        )
        cv2.imencode(".png", image)[1].tofile(args.png)
    print(f"Ułożono {len(placed)} klocków, {seconds:.1f} s ruchu, {count} próbek bez ostrzeżeń.")


if __name__ == "__main__":
    main()

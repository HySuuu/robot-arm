"""Kontrola demonstracji offline z opcjonalnym zapisem ostatniego widoku."""
import argparse

import cv2
import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, draw_model, risks
from host.simulation.collision import box_contacts, checkpoints
from host.simulation.tower import Lift, feeder, slot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--png", help="Plik PNG z widokiem wieży")
    args = parser.parse_args()
    cfg = load_config()
    previous = None
    placed = []
    count = 0
    seconds = 0
    for i in range(9):
        target = slot(i)
        if np.abs(target.obstacle().mesh()[:, :, :2]).max() > 170:
            raise RuntimeError("Poza płytą")
        lift = Lift(cfg, feeder(), target, previous, placed.copy())
        for t, _ in checkpoints(lift.rows):
            angles, brick = lift.frame(t)
            parts = assembly(angles, cfg)[0]
            pairs = risks(parts, placed, brick.box) + box_contacts(parts, brick.box, "klocek", pads=True)
            if pairs:
                raise RuntimeError(f"Klocek {i+1}, {t:.2f} s, ryzyko {pairs}")
            count += 1
        if not lift.success():
            raise RuntimeError(f"Nieudana próba {i+1}")
        reserve = lift.stability(placed)
        if reserve <= 0:
            raise RuntimeError(f"Niestabilna warstwa przy klocku {i+1}")
        print(f"Klocek {i+1}, margines {reserve:.2f} mm, kontakty z podłożem {lift.sim.brick.impacts}")
        seconds += lift.duration
        previous = lift.rows[-1]
        placed.append(target.obstacle())
    if args.png:
        image, _ = draw_model(angles, cfg, azimuth=14, elevation=28, zoom=1.48, prop=brick, objects=placed[:-1])
        cv2.imencode(".png", image)[1].tofile(args.png)
    print(f"Ułożono {len(placed)} klocków, {seconds:.1f} s ruchu, {count} próbek bez ostrzeżeń.")


if __name__ == "__main__":
    main()

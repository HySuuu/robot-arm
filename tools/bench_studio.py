"""Porównanie czasu renderowania CPU bez Tk i przesyłania obrazu."""

from statistics import median
from time import perf_counter

from host.config import load_config
from host.simulation.assembly import draw_model


def main():
    cfg = load_config()
    for focus in (False, True):
        samples = []
        for i in range(13):
            angles = cfg.rest_angles.copy()
            angles[0] += i
            start = perf_counter()
            draw_model(angles, cfg, -27, 22, focus=focus)
            samples.append(1000 * (perf_counter() - start))
        print("Zbliżenie" if focus else "Całość", round(median(samples[1:]), 1), "ms")


if __name__ == "__main__":
    main()

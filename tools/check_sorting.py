"""Kontrola demonstracji bez okien, USB i kamery."""

from host.config import load_config
from host.simulation.sorting import inspect_moves, schedule
from host.vision.sorting import example, scan


def main():
    cfg = load_config()
    for mode in (False, True):
        items, _ = scan(*example())
        count = sum(1 for _ in inspect_moves(schedule(items, cfg, mode)))
        print("Kształt" if mode else "Kolor", len(items), "elementy,", count, "próbek bez ostrzeżeń")


if __name__ == "__main__":
    main()

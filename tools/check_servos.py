"""Audyt trajektorii wieży po transmisji i kwantyzacji PWM."""

import argparse
import math

import numpy as np

from host.config import load_config
from host.simulation.assembly import assembly, risks
from host.simulation.collision import checkpoints
from host.simulation.scene import geometry
from host.simulation.servo import command, ramp
from host.simulation.tower import feeder, route, slot


def audit(cfg, precise, pwm, margin, dynamic=False):
    previous = None
    placed = []
    count = hits = low = 0
    worst = 0
    minimum = math.inf
    for i in range(9):
        rows = route(cfg, feeder(cfg.block), slot(i, cfg.block), previous)
        previous = rows[-1]
        samples = (
            ramp(rows, cfg, precise, pwm)
            if dynamic
            else ((a, command(a, cfg, precise, pwm)) for _, a in checkpoints(rows))
        )
        last = None
        for angles, actual in samples:
            if actual != last:
                parts, tip, _ = assembly(actual, cfg)
                height = min(float(parts[k][:, :, 2].min()) for k in parts if k.startswith("szczeka"))
                collision = bool(risks(parts, placed))
                last = actual
            minimum = min(minimum, height)
            worst = max(worst, np.linalg.norm(tip - geometry(angles, cfg)[0][-1]))
            hits += collision
            low += height < margin
            count += 1
        placed.append(slot(i, cfg.block).obstacle())
    print(
        f"{count} próbek, kolizje ramienia: {hits}, poniżej marginesu: {low}, "
        f"min. Z szczęk: {minimum:.3f} mm, maks. błąd TCP: {worst:.3f} mm"
    )
    return not (hits or low)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", choices=["legacy", "Q"])
    parser.add_argument("--ramp", action="store_true", help="Uwzględnij transmisję i rampę firmware")
    parser.add_argument("--no-pwm", action="store_true")
    parser.add_argument("--margin", type=float, default=1.0, help="Prześwit szczęk nad stołem w mm")
    args = parser.parse_args()
    if not math.isfinite(args.margin) or args.margin < 0:
        parser.error("Niepoprawny margines")
    cfg = load_config()
    precise = cfg.serial.precise_angles if args.protocol is None else args.protocol == "Q"
    print("Q" if precise else "legacy", "bez PWM" if args.no_pwm else "PWM")
    raise SystemExit(0 if audit(cfg, precise, not args.no_pwm, args.margin, args.ramp) else 1)

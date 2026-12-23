"""Plan a virtual tower from a single rectified camera observation."""

from dataclasses import asdict
from math import hypot

import cv2
import numpy as np

from host.config import BLOCK
from host.config.tools import require
from host.simulation.assembly import overlap
from host.simulation.physics import Material
from host.simulation.stability import footprint
from host.simulation.tower import Block, slot
from host.simulation.workbench import record
from host.stand import MAT
from host.vision.platform import LEFT, TOP, WIDTH

from .alignment import target
from .jenga import attempt, capacity, orders, status
from .watch import board_demo


def demo_scattered():
    image = board_demo(True)
    image[2 * (TOP - 150) : 2 * (TOP + 150), 2 * (MAT[0] - LEFT) :] = 27
    for x, y, a in [
        (205, -125, 85),
        (252, -120, 90),
        (298, -125, 95),
        (205, -10, 90),
        (250, -5, 95),
        (298, 0, 85),
        (60, -215, 0),
        (55, -262, 5),
        (60, 215, 175),
    ]:
        corners = cv2.boxPoints(((2 * (x - LEFT), 2 * (TOP - y)), (150, 50), -a))
        cv2.fillConvexPoly(image, np.rint(corners).astype(np.int32), (136, 196, 234))
    return image


def validate_sources(tracks, model=None, size=BLOCK, most=9):
    if not 1 <= len(tracks) <= most or len(dict(tracks)) != len(tracks):
        raise ValueError(f"Potrzeba 1–{most} rozdzielonych klocków z unikalnymi ID.")
    for i, (key, obj) in enumerate(tracks):
        if obj.kind != "Klocek Jenga" or obj.z != 0:
            raise ValueError("Wymagane pojedyncze klocki na płycie.")
        if (obj.length, obj.width, obj.height) != size.size:
            raise ValueError(f"ID {key} ma inne wymiary niż klocek w konfiguracji.")
        p = footprint(obj)
        if p[:, 0].min() < 0 or p[:, 0].max() > LEFT + WIDTH or np.abs(p[:, 1]).max() > TOP:
            raise ValueError(f"ID {key} poza polem kamery.")
        if any(overlap(obj.box, b.box) for _, b in tracks[:i]):
            raise ValueError(f"ID {key} nakłada się na inny klocek.")
        if any(overlap(obj.box, target(j, model, size).obstacle().box) for j in range(most if model else 3)):
            raise ValueError(f"ID {key} zajmuje podstawę wieży. Odsuń klocek.")


def plan_scattered(
    cfg,
    tracks,
    cancel=lambda: False,
    progress=lambda *_: None,
    budget=None,
    *,
    defer=None,
    resume=None,
    camera=None,
):
    require(cfg.tool, "wieża")
    size, most = cfg.block, capacity(cfg)
    model = None
    initial = []
    if resume is not None:
        from .resume import inspect_tower

        tracks, initial, model = inspect_tower(tracks, resume, camera, size=size, layers=most // 3)
    fixed = {item["field"] - 1 for item in initial}
    validate_sources(tracks, model, size, most)
    material = Material(size.mass_g / 1000)
    count = len(tracks) + len(fixed)
    if budget is None:
        budget = max(36, 4 * count)
    rejected = []
    best = []
    tries = 0

    def search(history, left):
        nonlocal tries, best
        if cancel():
            raise InterruptedError("Anulowano")
        if len(history) > len(best):
            best = history
        if not left:
            return True
        layer = (len(fixed) + len(history)) // 3
        taken = fixed | {t.position for _, t in history}
        placed = [target(i, model, size).obstacle() for i in sorted(taken)]
        indices = dict.fromkeys(
            i for order in orders(layer, min(3, count - layer * 3), size) for i in order if i not in taken
        )
        previous = history[-1][1].last if history else None
        for index in indices:
            dst = target(index, model, size)
            for key, src in sorted(
                left.items(), key=lambda pair: (pair[0] == defer, hypot(pair[1].x - dst.x, pair[1].y - dst.y))
            ):
                if cancel():
                    raise InterruptedError("Anulowano")
                if tries >= budget:
                    return False
                tries += 1
                progress(key, index + 1)
                rest = left.copy()
                del rest[key]
                try:
                    trial = attempt(
                        cfg,
                        index,
                        previous,
                        placed,
                        material,
                        2.0,
                        cancel,
                        source=Block(src.x, src.y, src.yaw, size=size),
                        remaining=list(rest.values()),
                        target=dst,
                    )
                except ValueError as exc:
                    reason = str(exc)
                else:
                    reason = trial.reason
                if reason:
                    rejected.append(
                        dict(id=key, slot=index + 1, error=reason, prefix=[k for k, _ in history])
                    )
                elif search([*history, (key, trial)], rest):
                    return True
        return False

    search([], dict(tracks))
    if not best:
        raise ValueError("Brak trasy • " + (rejected[0]["error"] if rejected else "limit prób"))
    report = dict(
        count=count,
        completed=len(best) + len(fixed),
        **status(len(best) + len(fixed), count),
        unplaced=[k for k, _ in tracks if k not in {i for i, _ in best}],
        initial=initial,
        alignment=model,
        planned=len(best),
        minimum_mm=2.0,
        block_mm=list(size.size),
        material=asdict(material),
        sources=[dict(id=k, **record(obj)) for k, obj in tracks],
        steps=[dict(id=k, target=target(t.position, model, size).report(), **t.report(material)) for k, t in best],
        rejected=rejected,
        attempts=tries,
        deferred_id=defer,
        budget=budget,
    )
    return [t for _, t in best], report


def overlay(image, size=BLOCK):
    """Mark the reserved bottom layer on the rectified camera preview."""
    for i in range(3):
        points = footprint(slot(i, size))
        pixels = np.rint((points - [0, TOP]) * [2, -2]).astype(np.int32)
        cv2.polylines(image, [pixels], True, (220, 205, 36), 3, cv2.LINE_AA)
    cv2.putText(image, "WIEZA", (185, 615), 0, 0.7, (220, 205, 36), 2, cv2.LINE_AA)
    return image

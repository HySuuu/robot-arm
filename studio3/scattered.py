"""Plan a virtual tower from a single rectified camera observation."""

from dataclasses import asdict
from math import hypot

import cv2
import numpy as np

from host.simulation.assembly import overlap
from host.simulation.physics import Material
from host.simulation.stability import footprint
from host.simulation.tower import Block, slot
from host.vision.platform import LEFT, TOP, WIDTH

from .alignment import target
from .jenga import attempt, orders
from .watch import board_demo


def demo_scattered():
    image = board_demo(True)
    image[2 * (TOP - 150) : 2 * (TOP + 150), 2 * (30 - LEFT) : 2 * (270 - LEFT)] = 27
    for x, y, a in [
        (110, -200, 80),
        (180, -205, 90),
        (250, -195, 105),
        (110, -95, 90),
        (185, -90, 105),
        (260, -85, 85),
        (245, 30, 90),
        (240, 145, 80),
        (80, -290, 0),
    ]:
        corners = cv2.boxPoints(((2 * (x - LEFT), 2 * (TOP - y)), (150, 50), -a))
        cv2.fillConvexPoly(image, np.rint(corners).astype(np.int32), (136, 196, 234))
    return image


def validate_sources(tracks, model=None):
    if not 1 <= len(tracks) <= 9 or len(dict(tracks)) != len(tracks):
        raise ValueError("Potrzeba 1–9 rozdzielonych klocków z unikalnymi ID.")
    for i, (key, obj) in enumerate(tracks):
        if obj.kind != "Klocek Jenga" or obj.z != 0:
            raise ValueError("Wymagane pojedyncze klocki na płycie.")
        p = footprint(obj)
        if p[:, 0].min() < 0 or p[:, 0].max() > LEFT + WIDTH or np.abs(p[:, 1]).max() > TOP:
            raise ValueError(f"ID {key} poza polem kamery.")
        if any(overlap(obj.box, b.box) for _, b in tracks[:i]):
            raise ValueError(f"ID {key} nakłada się na inny klocek.")
        if any(overlap(obj.box, target(j, model).obstacle().box) for j in range(9 if model else 3)):
            raise ValueError(f"ID {key} zajmuje podstawę wieży. Odsuń klocek.")


def plan_scattered(
    cfg,
    tracks,
    cancel=lambda: False,
    progress=lambda *_: None,
    budget=36,
    *,
    defer=None,
    resume=None,
    camera=None,
):
    model = None
    initial = []
    if resume is not None:
        from .resume import inspect_tower

        tracks, initial, model = inspect_tower(tracks, resume, camera)
    fixed = {item["field"] - 1 for item in initial}
    validate_sources(tracks, model)
    material = Material()
    count = len(tracks) + len(fixed)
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
        placed = [target(i, model).obstacle() for i in sorted(taken)]
        indices = dict.fromkeys(
            i for order in orders(layer, min(3, count - layer * 3)) for i in order if i not in taken
        )
        previous = history[-1][1].last if history else None
        for index in indices:
            dst = target(index, model)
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
                        source=Block(src.x, src.y, src.yaw),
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
        initial=initial,
        alignment=model,
        planned=len(best),
        minimum_mm=2.0,
        material=asdict(material),
        sources=[dict(id=k, **asdict(obj)) for k, obj in tracks],
        steps=[dict(id=k, target=asdict(target(t.position, model)), **t.report(material)) for k, t in best],
        rejected=rejected,
        attempts=tries,
        deferred_id=defer,
        budget=budget,
    )
    return [t for _, t in best], report


def overlay(image):
    """Mark the reserved bottom layer on the rectified camera preview."""
    for i in range(3):
        points = footprint(slot(i))
        pixels = np.rint((points - [0, TOP]) * [2, -2]).astype(np.int32)
        cv2.polylines(image, [pixels], True, (220, 205, 36), 3, cv2.LINE_AA)
    cv2.putText(image, "WIEZA", (185, 615), 0, 0.7, (220, 205, 36), 2, cv2.LINE_AA)
    return image

"""Plan whole layers in a simulated feeder scene, without touching the live scene."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from itertools import permutations
import math

import numpy as np

from host.config import BLOCK
from host.config.tools import require
from host.simulation.collision import checkpoints
from host.simulation.physics import Material
from host.simulation.stability import margin
from host.simulation.stacking import nominal, robust_order, simulate, stack
from host.simulation.tower import Lift, feeder, layer_limit, slot

from .checker import CollisionChecker, Track
from .results import progress as plan_progress

SAMPLES = 300


def status(completed, count):
    """Pola raportu, po których widać, że plan nie kończy wieży."""
    return dict(status=plan_progress(completed, count).value, missing=count - completed)


@dataclass
class Trial:
    position: int
    frames: list
    last: list
    reserve: float
    reason: str
    conflict: object = None
    samples: list = field(default_factory=list)  # (kąty, czas, ładunek) z kontrolę kolizji

    def report(self, material):
        t, _, brick = self.frames[-1]
        return dict(
            slot=self.position + 1,
            seconds=t,
            peak_n=brick.peak_force_n,
            reserve_n=2 * material.normal_n * material.friction - brick.peak_force_n,
            margin_mm=self.reserve if math.isfinite(self.reserve) else None,
            impacts=brick.impacts,
            slipped=bool(brick.slipped),
            error=self.reason,
            collision=self.conflict and self.conflict.report(),
        )


def orders(layer, n, size=BLOCK):
    """Prefer stable prefixes and a centred partial layer, then shorter feeder trips."""
    start = 3 * layer
    base = [slot(i, size) for i in range(start)]
    source = feeder(size)
    middle = slot(start + 1, size)

    def score(order):
        blocks = base.copy()
        margins = []
        offset = travel = 0.0
        for i, k in enumerate(order, 1):
            b = slot(k, size)
            blocks.append(b)
            margins.append(margin(blocks))
            travel += math.hypot(source.x - b.x, source.y - b.y)
            offset += (
                math.hypot(
                    sum(x.x - middle.x for x in blocks[start:]), sum(x.y - middle.y for x in blocks[start:])
                )
                / i
            )
        return -round(min(margins), 3), round(offset, 3), travel

    return sorted(permutations(range(start, start + 3), n), key=score)


def attempt(
    cfg, index, previous, placed, material, minimum, cancel, *, source=None, remaining=(), target=None
):
    size = cfg.block
    target = target or slot(index, size)
    obstacles = [*placed, *remaining]
    lift = Lift(cfg, source or feeder(size), target, previous, obstacles)
    lift.sim.brick.material = material
    frames = []
    reason = ""
    track = Track(CollisionChecker(cfg, [o.box for o in obstacles], cancelled=cancel))
    before = 0.0
    for t, _ in checkpoints(lift.rows):
        if cancel():
            raise InterruptedError("Anulowano")
        q, brick = lift.frame(t)
        frames.append((t, q, deepcopy(brick)))
        if brick.slipped:
            reason = "Poślizg"
            break
        conflict = track.feed(q, t - before, track.load(brick.box, brick.held, q))
        before = t
        if conflict:
            reason = conflict.text()
            break
    reserve = float("-inf")
    if not reason:
        if not lift.success():
            reason = "Nie potwierdzono odłożenia"
        else:
            reserve = lift.stability(placed)
            if reserve <= 0 or reserve + 1e-5 < minimum:
                reason = "Za mały margines podparcia"
    return Trial(index, frames, lift.rows[-1], reserve, reason, track.conflict, track.samples)


def check_pieces(trial, order, pieces, size, minimum):
    """Zapas policzony z mas i wymiarów kompletu może odrzucić próbę poprawną dla równych klocków."""
    history, _ = stack(order, pieces[: len(order)], size)
    trial.reserve = min(trial.reserve, history[-1])
    if trial.reserve <= 0 or trial.reserve + 1e-5 < minimum:
        trial.reason = "Za mały margines podparcia"


def capacity(cfg):
    """Największa liczba klocków w wieży, którą obejmuje zasięg ramienia."""
    return 3 * layer_limit(cfg)


def build(
    cfg,
    count=9,
    material=None,
    minimum=2.0,
    cancel=lambda: False,
    progress=lambda *_: None,
    *,
    pieces=None,
    spread=None,
):
    """pieces: zmierzone klocki w kolejności podawania. spread: rozrzuty, które włączają kolejność odporną."""
    require(cfg.tool, "wieża")
    if material is None:
        material = Material(cfg.block.mass_g / 1000)
    most = capacity(cfg)
    if type(count) is not int or not 1 <= count <= most or not math.isfinite(minimum) or minimum < 0:
        raise ValueError(f"Wybierz 1–{most} klocków i nieujemny margines")
    if pieces is not None and len(pieces) < count:
        raise ValueError(f"Komplet ma {len(pieces)} klocków, wybrano {count}.")
    wanted, robust_mm = None, None
    if spread is not None:
        wanted, robust_mm = robust_order(count, cfg.block, spread, pieces, cancel=cancel)
    accepted = []
    rejected = []
    for layer in range((count + 2) // 3):
        cache = {}
        best = []
        ranked = orders(layer, min(3, count - layer * 3), cfg.block)
        if wanted:
            first = tuple(wanted[3 * layer : 3 * layer + 3])
            ranked.sort(key=lambda order: order != first)
        for order in ranked:
            branch = []
            for pos, index in enumerate(order):
                if cancel():
                    raise InterruptedError("Anulowano")
                key = order[: pos + 1]
                if key not in cache:
                    history = accepted + branch
                    progress(len(history) + 1, index + 1)
                    piece = pieces[len(history)] if pieces else None
                    cache[key] = attempt(
                        cfg,
                        index,
                        history[-1].last if history else None,
                        [slot(t.position, cfg.block).obstacle() for t in history],
                        replace(material, mass_kg=piece.mass_g / 1000) if piece else material,
                        minimum,
                        cancel,
                    )
                    if pieces and not cache[key].reason:
                        order_now = [t.position for t in history] + [index]
                        check_pieces(cache[key], order_now, pieces, cfg.block, minimum)
                    if cache[key].reason:
                        rejected.append(
                            dict(prefix=[t.position + 1 for t in history], **cache[key].report(material))
                        )
                trial = cache[key]
                branch.append(trial)
                if trial.reason:
                    if len(branch) > len(best):
                        best = branch.copy()
                    break
            else:
                accepted.extend(branch)
                break
        else:
            accepted.extend(best)
            break
    report = dict(
        count=count,
        minimum_mm=minimum,
        block_mm=list(cfg.block.size),
        material=asdict(material),
        completed=sum(not trial.reason for trial in accepted),
        steps=[t.report(material) for t in accepted],
        rejected=rejected,
    )
    report.update(status(report["completed"], count))
    done = [t.position for t in accepted if not t.reason]
    if pieces:
        for step, piece in zip(report["steps"], pieces):
            step["block_id"] = piece.id
    if done:
        used = pieces[: len(done)] if pieces else nominal(len(done), cfg.block)
        report["supports"] = [s.report() for s in stack(done, used, cfg.block)[1].supports()]
    if spread is not None and done:
        margins, overlaps = simulate(done, cfg.block, spread, SAMPLES, 1, pieces, cancel)
        report["tolerance"] = dict(
            spread=asdict(spread),
            samples=SAMPLES,
            order_p5_mm=robust_mm,
            p5_mm=float(np.percentile(np.maximum(margins[:, -1], -1e3), 5)),
            stable=float((margins[:, -1] > 0).mean()),
            above_minimum=float((margins[:, -1] >= minimum).mean()),
            neighbour_hits=float((overlaps > 0).mean()),
        )
    return accepted, report

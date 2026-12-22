"""Plan whole layers in a simulated feeder scene, without touching the live scene."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from itertools import permutations
import math

from host.simulation.assembly import assembly, risks
from host.simulation.collision import box_contacts, checkpoints
from host.simulation.physics import Material
from host.simulation.stability import margin
from host.simulation.tower import Lift, feeder, slot


@dataclass
class Trial:
    position: int
    frames: list
    last: list
    reserve: float
    reason: str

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
        )


def orders(layer, n):
    """Prefer stable prefixes and a centred partial layer, then shorter feeder trips."""
    start = 3 * layer
    base = [slot(i) for i in range(start)]
    source = feeder()
    middle = slot(start + 1)

    def score(order):
        blocks = base.copy()
        margins = []
        offset = travel = 0.0
        for i, k in enumerate(order, 1):
            b = slot(k)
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
    target = target or slot(index)
    obstacles = [*placed, *remaining]
    lift = Lift(cfg, source or feeder(), target, previous, obstacles)
    lift.sim.brick.material = material
    frames = []
    reason = ""
    for t, _ in checkpoints(lift.rows):
        if cancel():
            raise InterruptedError("Anulowano")
        q, brick = lift.frame(t)
        frames.append((t, q, deepcopy(brick)))
        if brick.slipped:
            reason = "Poślizg"
            break
        parts = assembly(q, cfg)[0]
        hits = risks(parts, obstacles, brick.box) + box_contacts(parts, brick.box, "klocek", pads=True)
        if hits:
            reason = "Kolizja • " + " / ".join(hits[0])
            break
    reserve = float("-inf")
    if not reason:
        if not lift.success():
            reason = "Nie potwierdzono odłożenia"
        else:
            reserve = lift.stability(placed)
            if reserve <= 0 or reserve + 1e-5 < minimum:
                reason = "Za mały margines podparcia"
    return Trial(index, frames, lift.rows[-1], reserve, reason)


def build(cfg, count=9, material=None, minimum=2.0, cancel=lambda: False, progress=lambda *_: None):
    if material is None:
        material = Material()
    if type(count) is not int or not 1 <= count <= 9 or not math.isfinite(minimum) or minimum < 0:
        raise ValueError("Wybierz 1–9 klocków i nieujemny margines")
    accepted = []
    rejected = []
    for layer in range((count + 2) // 3):
        cache = {}
        best = []
        for order in orders(layer, min(3, count - layer * 3)):
            branch = []
            for pos, index in enumerate(order):
                if cancel():
                    raise InterruptedError("Anulowano")
                key = order[: pos + 1]
                if key not in cache:
                    history = accepted + branch
                    progress(len(history) + 1, index + 1)
                    cache[key] = attempt(
                        cfg,
                        index,
                        history[-1].last if history else None,
                        [slot(t.position).obstacle() for t in history],
                        material,
                        minimum,
                        cancel,
                    )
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
        material=asdict(material),
        completed=sum(not trial.reason for trial in accepted),
        steps=[t.report(material) for t in accepted],
        rejected=rejected,
    )
    return accepted, report

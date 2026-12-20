"""Planowanie offline dla płaskich elementów o wysokości 15 mm."""

from dataclasses import dataclass, replace

from host.simulation.assembly import overlap
from host.simulation.scene import geometry
from host.simulation.show import motion_duration, plan, sample
from host.simulation.tower import pose
from host.vision.sorting import COLORS, SHAPES_2D


@dataclass
class Move:
    source: object
    target: object
    rows: list
    others: list
    cfg: object

    @property
    def duration(self):
        return motion_duration(self.rows)

    def frame(self, t):
        index, angles = sample(self.rows, t)
        return self.state(index, angles)

    def state(self, index, angles):
        phase = index - (len(self.rows) - 8)
        if phase <= 2:
            item = self.source
        elif phase >= 6:
            item = self.target
        else:
            x, y, z = geometry(angles, self.cfg)[0][-1]
            item = replace(
                self.source,
                x=float(x),
                y=float(y),
                z=max(0.0, float(z) - 3),
                yaw=float((angles[0] - angles[4] + 90) % 180),
            )
        return angles, item


def schedule(items, cfg, by_shape=False):
    if not 1 <= len(items) <= 6:
        raise ValueError("Wymagane 1–6 elementów.")
    groups = SHAPES_2D if by_shape else COLORS
    counts = [0] * 3
    placed = []
    moves = []
    previous = None
    for i, src in enumerate(items):
        col = groups.index(src.shape if by_shape else src.color)
        if counts[col] >= 2:
            raise ValueError("Każda grupa mieści dwa elementy.")
        dst = replace(src, x=(115, 175, 235)[col], y=115 - 60 * counts[col], yaw=0.0)
        counts[col] += 1
        others = placed + items[i + 1 :]
        if any(overlap(obj.box, other.box) for obj in (src, dst) for other in others):
            raise ValueError("Zajęte pole odkładania lub nakładające się obiekty.")
        gap = src.length
        rows = [
            pose(cfg, obj, z, g, secs)
            for obj, z, g, secs in (
                (src, 60, gap + 12, 2.4),
                (src, 3, gap + 12, 1.3),
                (src, 3, gap, 0.7),
                (src, 60, gap, 1.3),
                (dst, 60, gap, 2.6),
                (dst, 3, gap, 1.3),
                (dst, 3, gap + 12, 0.7),
                (dst, 60, gap + 12, 1.3),
            )
        ]
        if previous is not None:
            rows.insert(0, previous)
        rows = plan(rows, cfg)
        previous = rows[-1]
        placed.append(dst)
        moves.append(Move(src, dst, rows, others, cfg))
    return moves


def pad_box(item):
    """Match the pad allowance to the long axis used for the end grip."""
    center, axes, half = item.box
    return center, axes[:, [1, 0, 2]], half[[1, 0, 2]]


def inspect_moves(moves):
    from host.simulation.assembly import assembly, risks
    from host.simulation.collision import box_contacts, checkpoints

    for i, move in enumerate(moves, 1):
        for t, _ in checkpoints(move.rows):
            angles, item = move.frame(t)
            parts = assembly(angles, move.cfg)[0]
            pairs = risks(parts, move.others, item.box) + box_contacts(
                parts, pad_box(item), "element", pads=True
            )
            if pairs:
                a, b = pairs[0]
                raise ValueError(f"Element {i}, {t:.2f} s • ryzyko kontaktu {a} / {b}")
            yield i, t

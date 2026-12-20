"""Planowanie offline wieży z chwytaniem za czoła klocka."""

from dataclasses import dataclass
import math

import numpy as np

from host.ik import solve_tip_2d
from host.simulation.assembly import rotation
from host.simulation.physics import Transfer
from host.simulation.show import motion_duration, plan, sample
from host.simulation.stability import contact, margin
from host.simulation.workbench import Obstacle


@dataclass(frozen=True)
class Block:
    x: float
    y: float
    yaw: float  # kierunek długiej osi w stopniach
    z: float = 0

    def obstacle(self):
        return Obstacle("Klocek Jenga", self.x, self.y, self.z, 75, 25, 15, self.yaw)


def slot(index):
    layer, column = divmod(index, 3)
    if not 0 <= layer < 3:
        raise ValueError("Wieża mieści do 9 klocków.")
    shift = (column - 1) * 25
    local = [162, shift, 0] if layer % 2 else [162 + shift, 0, 0]
    x, y, _ = rotation(2, 45) @ local
    return Block(float(x), float(y), 45 if layer % 2 else 135, 15 * layer)


def feeder():
    angle = math.radians(-35)
    return Block(150 * math.cos(angle), 150 * math.sin(angle), 55)


def pose(cfg, block, height, gap, seconds):
    az = math.degrees(math.atan2(block.y, block.x))
    roll = (az - block.yaw) % 180
    ik = solve_tip_2d(math.hypot(block.x, block.y), height, desired_pitch_deg=-90, cfg=cfg)
    if not ik.reachable or not ik.within_limits:
        raise ValueError(f"Poza zasięgiem przy X={block.x:.0f} Y={block.y:.0f} Z={height:.0f} mm.")
    g = cfg.gripper
    grip = 90 + (gap - g.w_center) / (g.direction * g.mm_per_deg)
    return [seconds, 90 + az, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, roll, grip]


def route(cfg, source, target, previous=None):
    rows = [
        pose(cfg, source, 60, 87, 2.4),
        pose(cfg, source, 3, 87, 1.3),
        pose(cfg, source, 3, 75, 0.7),
        pose(cfg, source, 60, 75, 1.3),
        pose(cfg, target, 60, 75, 2.6),
        pose(cfg, target, target.z + 19, 75, 1.3),
        pose(cfg, target, target.z + 19, 87, 0.7),
        pose(cfg, target, 60, 87, 1.3),
    ]
    if previous is not None:
        rows.insert(0, previous)
    return plan(rows, cfg)


class Lift:
    def __init__(self, cfg, source, target, previous=None, placed=None):
        self.target = target
        self.rows = route(cfg, source, target, previous)
        self.duration = motion_duration(self.rows)
        self.sim = Transfer(self.rows, cfg, 75)
        brick = self.sim.brick
        brick.center = np.array([source.x, source.y, 7.5])
        brick.axes = rotation(2, source.yaw - 90)
        if placed is None:
            brick.support = target
        else:

            def floor(center, axes):
                yaw = math.degrees(math.atan2(axes[1, 1], axes[0, 1]))
                block = Block(*center[:2], yaw)
                return max((b.z + 15 for b in placed if contact(block, b) is not None), default=0)

            brick.support = floor
        brick.restitution = 0.2

    def frame(self, elapsed):
        t = min(self.duration, elapsed)
        angles = sample(self.rows, t)[1]
        return angles, self.sim.view(t, angles)

    def stability(self, placed):
        b = self.sim.brick
        yaw = math.degrees(math.atan2(b.axes[1, 1], b.axes[0, 1]))
        landed = Block(*b.center[:2], yaw, self.target.z)
        return margin([*placed, landed])

    def success(self):
        brick = self.sim.brick
        t = self.target
        return (
            brick.lifted
            and brick.released
            and not brick.held
            and brick.impacts > 0
            and not brick.velocity.any()
            and np.linalg.norm(brick.center - [t.x, t.y, t.z + 7.5]) < 0.5
            and abs(brick.axes[:, 1] @ rotation(2, t.yaw)[:, 0]) > 0.999
        )

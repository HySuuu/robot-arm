"""Planowanie offline wieży z chwytaniem za czoła klocka."""

from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np

from host.config import BLOCK, BlockConfig
from host.config.fitting import servo
from host.config.tools import require
from host.ik import solve_tcp
from host.simulation.assembly import rotation
from host.simulation.physics import Transfer
from host.simulation.show import motion_duration, plan, sample
from host.simulation.stability import contact, margin
from host.simulation.workbench import Obstacle
from host.stand import PICK_R, TOWER

PICK_Z = 3  # końcówka nad dnem chwytanego klocka [mm]
OPEN = 12  # zapas rozwarcia szczęk przy klocku [mm]
RELEASE = 4  # końcówka nad górą układanej warstwy, szczęki mijają sąsiednie klocki [mm]
TRAVEL = 60  # najniższy przejazd z klockiem [mm]
CLEAR = 15  # przejazd nad górą układanej warstwy [mm], klocek wystaje PICK_Z pod końcówkę
MOST_LAYERS = 40  # granica przeszukiwania zasięgu, wyższej wieży nie obejmie żaden układ ramienia


@dataclass(frozen=True)
class Block:
    x: float
    y: float
    yaw: float  # kierunek długiej osi w stopniach
    z: float = 0
    size: BlockConfig = BLOCK

    @property
    def length(self):
        return self.size.length_mm

    @property
    def width(self):
        return self.size.width_mm

    @property
    def height(self):
        return self.size.height_mm

    def obstacle(self):
        return Obstacle("Klocek Jenga", self.x, self.y, self.z, *self.size.size, self.yaw)

    def report(self):
        return dict(x=self.x, y=self.y, yaw=self.yaw, z=self.z)


def slot(index, size=BLOCK):
    """Nominalne miejsce klocka. Liczbę warstw ogranicza layer_limit, a nie ta funkcja."""
    if index < 0:
        raise ValueError("Pola wieży numeruje się od 0.")
    layer, column = divmod(index, 3)
    shift = (column - 1) * (size.width_mm + size.gap_mm)
    x, y = TOWER
    if layer % 2:
        return Block(float(x), float(y + shift), 0.0, size.height_mm * layer, size)
    return Block(float(x + shift), float(y), 90.0, size.height_mm * layer, size)


def feeder(size=BLOCK):
    angle = math.radians(-35)
    return Block(PICK_R * math.cos(angle), PICK_R * math.sin(angle), 55, size=size)


def pose(cfg, block, height, gap, seconds):
    az = math.degrees(math.atan2(block.y, block.x))
    roll = (az - block.yaw) % 180
    base, ik = solve_tcp((block.x, block.y, height), pitch_deg=-90, roll_deg=roll, cfg=cfg)
    for _ in range(3 if any(cfg.tool.offset[1:]) else 0):
        # Boczne przesunięcie TCP obraca podstawę, więc obrót szczęk trzeba skorygować.
        roll = (base - 90 - block.yaw) % 180
        base, ik = solve_tcp((block.x, block.y, height), pitch_deg=-90, roll_deg=roll, cfg=cfg)
    if not ik.reachable or not ik.within_limits:
        raise ValueError(f"Poza zasięgiem przy X={block.x:.0f} Y={block.y:.0f} Z={height:.0f} mm.")
    grip = servo(cfg, gap)
    return [seconds, base, ik.servo_shoulder_deg, ik.servo_elbow_deg, ik.servo_wrist_deg, roll, grip]


def travel(target):
    """Wysokość przejazdu. Rośnie z warstwą, żeby klocek minął górę wieży."""
    return max(TRAVEL, target.z + target.height + CLEAR)


def route(cfg, source, target, previous=None):
    require(cfg.tool, "wieża")
    grip, wide = target.length, target.length + OPEN
    if not cfg.gripper.w_min <= grip < wide <= cfg.gripper.w_max:
        raise ValueError(
            f"Klocek {grip:g} mm wymaga rozwarcia {wide:g} mm, chwytak otwiera się do {cfg.gripper.w_max:g} mm."
        )
    high, drop = travel(target), target.z + target.height + RELEASE
    rows = [
        pose(cfg, source, high, wide, 2.4),
        pose(cfg, source, PICK_Z, wide, 1.3),
        pose(cfg, source, PICK_Z, grip, 0.7),
        pose(cfg, source, high, grip, 1.3),
        pose(cfg, target, high, grip, 2.6),
        pose(cfg, target, drop, grip, 1.3),
        pose(cfg, target, drop, wide, 0.7),
        pose(cfg, target, high, wide, 1.3),
    ]
    if previous is not None:
        rows.insert(0, previous)
    return plan(rows, cfg)


@lru_cache(maxsize=16)
def layer_limit(cfg, size=None):
    """Najwyższa warstwa, której wszystkie pola mają trasę z podajnika. Kolizje sprawdza planer."""
    size = size or cfg.block
    for layer in range(MOST_LAYERS):
        try:
            for column in range(3):
                route(cfg, feeder(size), slot(3 * layer + column, size))
        except ValueError:
            return layer
    return MOST_LAYERS


class Lift:
    def __init__(self, cfg, source, target, previous=None, placed=None):
        self.target = target
        self.rows = route(cfg, source, target, previous)
        self.duration = motion_duration(self.rows)
        self.sim = Transfer(self.rows, cfg, target.length, size=target.size)
        brick = self.sim.brick
        brick.center = np.array([source.x, source.y, target.height / 2])
        brick.axes = rotation(2, source.yaw - 90)
        if placed is None:
            brick.support = target
        else:

            def floor(center, axes):
                yaw = math.degrees(math.atan2(axes[1, 1], axes[0, 1]))
                block = Block(*center[:2], yaw, size=target.size)
                return max((b.z + b.height for b in placed if contact(block, b) is not None), default=0)

            brick.support = floor
        brick.restitution = 0.2

    def frame(self, elapsed):
        t = min(self.duration, elapsed)
        angles = sample(self.rows, t)[1]
        return angles, self.sim.view(t, angles)

    def stability(self, placed):
        b = self.sim.brick
        yaw = math.degrees(math.atan2(b.axes[1, 1], b.axes[0, 1]))
        landed = Block(*b.center[:2], yaw, self.target.z, self.target.size)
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
            and np.linalg.norm(brick.center - [t.x, t.y, t.z + t.height / 2]) < 0.5
            and abs(brick.axes[:, 1] @ rotation(2, t.yaw)[:, 0]) > 0.999
        )

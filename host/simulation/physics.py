"""Model jednego poziomego klocka Jenga. Pozycje w mm, czas w s, siły w N."""

from dataclasses import dataclass
import math

import numpy as np

from host.config import BLOCK
from host.simulation.assembly import rotation
from host.simulation.hardware_view import cube
from host.simulation.scene import geometry
from host.simulation.show import sample
from host.stand import PICK_R

G = 9810.0


@dataclass(frozen=True)
class Material:
    mass_kg: float = 0.018
    friction: float = 0.45
    normal_n: float = 0.6  # na jedną szczękę

    def __post_init__(self):
        if not (self.mass_kg > 0 and self.friction >= 0 and self.normal_n >= 0) or not all(
            map(math.isfinite, (self.mass_kg, self.friction, self.normal_n))
        ):
            raise ValueError("Niepoprawna masa, tarcie lub nacisk.")


class Brick:
    """Chwyt pionowy, sztywne związanie po kontakcie, swobodny lot po zwolnieniu."""

    def __init__(self, width, base, material=Material(), size=BLOCK):
        self.material = material
        self.size = np.array([size.length_mm + size.width_mm - width, width, size.height_mm])
        self.rest = size.height_mm / 2  # wysokość środka klocka na blacie
        self.axes = rotation(2, base - 90)
        self.center = self.axes @ [PICK_R, 0, self.rest]
        self.velocity = np.zeros(3)
        self.held = self.dropped = self.lifted = self.slipped = False
        self.previous_gap = None
        self.offset = None
        self.support = None
        self.restitution = 0.0
        self.impacts = 0
        self.peak_force_n = 0.0
        self.released = False
        self.floor = self.rest

    def __call__(self, tip, axes):
        return (cube() * self.size) @ self.axes.T + self.center

    @property
    def box(self):
        return self.center, self.axes, self.size / 2

    def placed(self, base):
        target = rotation(2, base - 90) @ [PICK_R, 0, self.rest]
        return (self.lifted and not self.held and not self.dropped
                and self.center[2] == self.rest and np.linalg.norm(self.center - target) < 3)

    @property
    def status(self):
        if self.held:
            return "Chwyt"
        if self.center[2] > self.floor:
            return "Spada"
        if self.slipped:
            return "Poślizg"
        return "Upuszczony" if self.dropped else "Na stole"

    def update(self, angles, cfg, dt):
        points, ends, _ = geometry(angles, cfg)
        tip = points[-1]
        gap = np.linalg.norm(ends[1] - ends[0])
        frame = rotation(2, angles[0] - angles[4])
        vertical = tip[2] - points[-2, 2] <= -0.999 * cfg.kinematics.l_tool_mm
        aligned = vertical
        half = self.size[1] / 2
        closing = self.previous_gap is not None and gap < self.previous_gap - 1e-8
        self.previous_gap = gap
        m = self.material
        capacity = 2 * m.friction * m.normal_n / m.mass_kg * 1000
        if not self.held and closing and aligned and self.center[2] == self.rest:
            x, y, z = frame.T @ (self.center - tip)
            contact = (abs(y) + abs(gap / 2 - half) <= 0.15 and abs(x) < self.size[0] / 2
                       and 1 <= z <= self.rest and abs(frame[:, 1] @ self.axes[:, 1]) > 0.9999)
            if contact:
                self.peak_force_n = max(self.peak_force_n, m.mass_kg * G / 1000)
            if contact and capacity < G:
                self.slipped = True
            elif contact:
                self.held = True
                self.offset = frame.T @ (self.center - tip)
                self.relative = frame.T @ self.axes
                self.velocity.fill(0)
                return
        if self.held:
            target = tip + frame @ self.offset
            velocity = (target - self.center) / dt
            demand = (velocity - self.velocity) / dt + [0, 0, G]
            opened = gap > self.size[1] + 0.1
            if aligned and not opened:
                self.peak_force_n = max(self.peak_force_n, float(np.linalg.norm(demand)) * m.mass_kg / 1000)
            if aligned and not opened and np.linalg.norm(demand) <= capacity:
                self.center = target
                self.axes = frame @ self.relative
                self.velocity = velocity
                self.lifted |= bool(target[2] > self.rest + 5)
                return
            self.held = False
            self.released = opened
            self.slipped |= not opened
        floor = self.rest
        if self.support and self.lifted:
            target = self.support
            if callable(target):
                floor += target(self.center, self.axes)
            elif math.hypot(self.center[0]-target.x, self.center[1]-target.y) < 1:
                floor += target.z
        self.floor = floor
        self.dropped |= bool(self.center[2] > floor + 0.5)
        if self.center[2] > floor + 1e-8 or self.velocity[2] > 0:
            flight = min(dt, (self.velocity[2] + math.sqrt(
                self.velocity[2] ** 2 + 2 * G * (self.center[2] - floor))) / G)
            self.center += self.velocity * flight
            self.center[2] -= G * flight**2 / 2
            self.velocity[2] -= G * flight
            if flight < dt or self.center[2] <= floor + 1e-8:
                self.center[2] = floor
                rebound = -self.velocity[2] * self.restitution
                self.impacts += 1
                self.velocity.fill(0)
                if rebound > G * dt / 2:
                    self.velocity[2] = rebound
        else:
            self.center[2] = floor
            self.velocity.fill(0)


class Transfer:
    """Stały krok niezależny od szybkości renderowania Studio."""

    def __init__(self, rows, cfg, width, material=Material(), size=BLOCK):
        self.rows, self.cfg = rows, cfg
        self.brick = Brick(width, rows[0][1], material, size)
        self.step = 0
        self.brick.update(rows[0][1:], cfg, 0.01)

    def advance(self, elapsed):
        while self.step < int(elapsed * 100 + 1e-7):
            self.step += 1
            self.brick.update(sample(self.rows, self.step / 100)[1], self.cfg, 0.01)
        return self.brick

    def view(self, elapsed, angles):
        """Wyrównaj renderowaną pozycję z bieżącą klatką bez zmiany stanu integratora."""
        from copy import copy

        brick = copy(self.advance(elapsed))
        if brick.held:
            frame = rotation(2, angles[0] - angles[4])
            brick.center = geometry(angles, self.cfg)[0][-1] + frame @ brick.offset
            brick.axes = frame @ brick.relative
        return brick

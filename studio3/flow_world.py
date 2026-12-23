"""Klocki na stole pod ramieniem w PyBullet. Stan można zapisać i przywrócić, więc debugger może się cofać.

Ramię jest prowadzone dokładnie po zadanych kątach. Symulowany jest ruch klocków, tarcie i siła szczęk.
"""

import math

import numpy as np

from host.config.fitting import opening
from host.simulation.materials import SURFACES
from host.simulation.scene import geometry
from host.simulation.workbench import SHAPES

from .grasp import PAD, Trial, jaw_force
from .physics import DARK, WOOD, G, box, world

STEP = 0.004  # stały krok fizyki [s], 10 kroków na klatkę programu
DENSITY = 0.64e-6  # kg/mm³, klocek 75 × 25 × 15 mm waży 18 g
JENGA = SHAPES[2]


def movable(objects):
    """Klocki, które mogą się poruszyć. Pozostałe obiekty sceny zostają przeszkodami."""
    return [o for o in objects if o.kind == JENGA]


def tool_frame(q, cfg):
    """Środek końcówki w metrach i osie dłoni w kolumnach: w poprzek, kierunek szczęk, do nadgarstka."""
    points, ends, roots = geometry(q, cfg)
    back = (roots[0] - ends[0]) / 25
    side = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
    return points[-1] / 1000, np.column_stack([np.cross(side, back), side, back])


def quaternion(m):
    """Kwaternion x, y, z, w z macierzy obrotu, stabilny dla każdego kąta."""
    w2 = np.array([1 + m[0, 0] - m[1, 1] - m[2, 2], 1 - m[0, 0] + m[1, 1] - m[2, 2],
                   1 - m[0, 0] - m[1, 1] + m[2, 2], 1 + np.trace(m)])  # fmt: skip
    i = int(np.argmax(w2))
    s = 2 * math.sqrt(w2[i])
    a, b, c = (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s
    d, e, f = (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s
    return [(s / 4, d, e, a), (d, s / 4, f, b), (e, f, s / 4, c), (a, b, c, s / 4)][i]


class Blocks:
    """Świat fizyki dla debuggera. Wszystkie dane poza silnikiem to bieżące kąty."""

    def __init__(self, cfg, q, objects):
        if cfg.tool.kind != "jenga":
            raise ValueError("Fizyka klocków opisuje szczęki chwytaka Jenga")
        self.cfg, self.q = cfg, list(q)
        self.context = world()
        self.b = self.context.__enter__()
        try:
            self.build(movable(objects))
        except BaseException:
            self.close()
            raise

    def build(self, blocks):
        b = self.b
        b.setTimeStep(STEP)
        b.setPhysicsEngineParameter(numSolverIterations=200, contactSlop=0, deterministicOverlappingPairs=1)
        table = box(b, [0, 0, -0.01], [2, 2, 0.02], color=DARK)
        b.changeDynamics(table, -1, lateralFriction=SURFACES["stół"].friction, restitution=0)
        self.blocks = []
        for o in blocks:
            size = [o.length, o.width, o.height]
            mass = DENSITY * o.length * o.width * o.height
            body = box(b, [0, 0, 0], [v / 1000 for v in size], mass, color=WOOD)
            b.changeDynamics(body, -1, lateralFriction=SURFACES["drewno"].friction, restitution=0, angularDamping=0)
            turn = math.radians(o.yaw) / 2
            b.resetBasePositionAndOrientation(
                body, [o.x / 1000, o.y / 1000, (o.z + o.height / 2) / 1000], [0, 0, math.sin(turn), math.cos(turn)]
            )
            self.blocks.append(body)
        pad = b.createCollisionShape(b.GEOM_BOX, halfExtents=[v / 2 for v in PAD])
        at, frame = tool_frame(self.q, self.cfg)
        reach, height = PAD[1] / 2, PAD[2] / 2
        self.hand = b.createMultiBody(
            baseMass=1, basePosition=at.tolist(), baseOrientation=quaternion(frame),
            linkMasses=[0.02] * 2, linkCollisionShapeIndices=[pad] * 2, linkVisualShapeIndices=[-1] * 2,
            linkPositions=[[0, -reach, height], [0, reach, height]], linkOrientations=[[0, 0, 0, 1]] * 2,
            linkInertialFramePositions=[[0, 0, 0]] * 2, linkInertialFrameOrientations=[[0, 0, 0, 1]] * 2,
            linkParentIndices=[0, 0], linkJointTypes=[b.JOINT_PRISMATIC] * 2,
            linkJointAxis=[[0, -1, 0], [0, 1, 0]],
        )  # fmt: skip
        guma = SURFACES["guma"]
        for i in range(2):
            b.changeDynamics(self.hand, i, lateralFriction=guma.friction, restitution=0,
                             contactStiffness=guma.stiffness / 4, contactDamping=guma.damping / 4)  # fmt: skip
            b.setCollisionFilterPair(self.hand, table, i, -1, 0)
            b.resetJointState(self.hand, i, opening(self.cfg, self.q[5]) / 2000)
        b.changeDynamics(self.hand, -1, linearDamping=0, angularDamping=0)
        b.setCollisionFilterPair(self.hand, self.hand, 0, 1, 0)
        self.limit = jaw_force(self.cfg, Trial().torque_ncm)

    def advance(self, frames):
        """Prowadzi dłoń przez klatki programu."""
        for q, dt in frames:
            start, end = np.array(self.q), np.array(q)
            n = round(dt / STEP)
            for k in range(1, n + 1):
                self.push(start + (end - start) * k / n)
            self.q = list(q)

    def push(self, q):
        b = self.b
        at, frame = tool_frame(q, self.cfg)
        now, turn = b.getBasePositionAndOrientation(self.hand)
        # Prędkość, z którą dłoń znajdzie się dokładnie w zadanym miejscu po jednym kroku.
        delta = frame @ np.array(b.getMatrixFromQuaternion(turn)).reshape(3, 3).T
        x, y, z, w = quaternion(delta)
        sign = 1 if w >= 0 else -1
        length = math.sqrt(x * x + y * y + z * z)
        spin = sign * 2 * math.atan2(length, abs(w)) / max(length, 1e-12) / STEP
        speed = (at - now) / STEP
        speed[2] += G * STEP
        b.resetBaseVelocity(self.hand, speed.tolist(), [x * spin, y * spin, z * spin])
        half = opening(self.cfg, float(q[5])) / 2000
        for i in range(2):
            b.setJointMotorControl2(self.hand, i, b.POSITION_CONTROL, targetPosition=half,
                                    force=self.limit, positionGain=0.4, maxVelocity=1)  # fmt: skip
        b.stepSimulation()

    def holding(self):
        """Czy obie szczęki dotykają tego samego klocka."""
        sides = [
            {o for o in self.blocks if self.b.getContactPoints(self.hand, o, linkIndexA=i)} for i in range(2)
        ]
        return bool(sides[0] & sides[1])

    def places(self):
        """Położenie klocków: x, y, z środka w mm i kwaternion."""
        rows = []
        for o in self.blocks:
            at, turn = self.b.getBasePositionAndOrientation(o)
            rows.append((*(1000 * v for v in at), *turn))
        return tuple(rows)

    def save(self):
        return self.b.saveState(), list(self.q)

    def restore(self, state):
        self.b.restoreState(state[0])
        self.q = list(state[1])

    def forget(self, state):
        self.b.removeState(state[0])

    def close(self):
        self.context.__exit__(None, None, None)

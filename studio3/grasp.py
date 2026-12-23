"""Chwyt klocka ze stołu w PyBullet: siła z momentu serwa, okładziny, tarcie i poślizg. Jednostki SI."""

from dataclasses import asdict, dataclass, fields, replace
import math

import numpy as np

from host.config.fitting import opening, servo
from host.simulation.actuator import Response, Servo
from host.simulation.materials import SURFACES, pair

from .physics import DARK, DT, TEAL, WOOD, G, visual, world

SLIP_MM = 1.0  # przesunięcie klocka względem szczęk uznane za poślizg
START_MM = 37.0  # rozwarcie przed chwytem
CLOSE_S = 1.0
LIFT_S = 0.6
LIFT_MM = 60.0
PULSE_S = 0.1
REST_S = 0.3
PAD = (0.035, 0.010, 0.030)
PHASES = ("zamykanie", "podnoszenie", "rozpędzanie", "jazda", "hamowanie", "postój")


@dataclass(frozen=True)
class Trial:
    """Komplet parametrów jednej próby. Wartości domyślne są założeniami."""

    torque_ncm: float = 1.8  # moment na zębatce chwytaka
    close_mm: float = 20.0  # zadane rozwarcie, mniejsze od klocka
    mass_g: float = 18.0
    width_mm: float = 25.0
    offset_mm: float = 0.0  # przesunięcie klocka w osi szczęk
    pad: str = "guma"
    pad_friction: float = 0.0  # 0 oznacza wartość z tabeli materiałów
    pad_stiffness: float = 0.0  # N/m, 0 jak wyżej
    acceleration: float = 4.0  # m/s² przy rozpędzaniu i hamowaniu
    delay_ms: float = 40.0
    lag_ms: float = 50.0
    deadband_deg: float = 1.0

    def __post_init__(self):
        numbers = [getattr(self, f.name) for f in fields(self) if f.name != "pad"]
        if not all(math.isfinite(v) for v in numbers) or min(v for v in numbers if v != self.offset_mm) < 0:
            raise ValueError("Parametry próby muszą być liczbami nieujemnymi")
        if self.pad not in SURFACES:
            raise ValueError("Nieznany materiał okładziny")
        if not 1 <= self.mass_g <= 500 or not 10 <= self.width_mm <= 35 or abs(self.offset_mm) > 5:
            raise ValueError("Masa 1–500 g, szerokość 10–35 mm, przesunięcie do 5 mm")
        if self.torque_ncm > 50 or self.acceleration > 100 or not 5 <= self.close_mm <= START_MM:
            raise ValueError("Moment do 50 N·cm, przyspieszenie do 100 m/s², rozwarcie 5–37 mm")
        # Sprawdzenie zakresów opóźnienia, martwej strefy, tarcia i sztywności.
        _ = self.response(None), self.surface

    @property
    def surface(self):
        base = SURFACES[self.pad]
        return replace(
            base,
            friction=self.pad_friction or base.friction,
            stiffness=self.pad_stiffness or base.stiffness,
        )

    def response(self, cfg):
        speed = cfg.firmware.max_speed_deg_s[5] if cfg else math.inf
        return Response(self.delay_ms / 1000, self.lag_ms / 1000, self.deadband_deg, speed)


def jaw_force(cfg, torque_ncm):
    """Nacisk jednej szczęki [N]. Moment zębatki dzieli się na dwie listwy, bez strat tarcia."""
    travel = math.degrees(cfg.gripper.mm_per_deg) * 1e-3  # zmiana rozwarcia na radian [m]
    return torque_ncm * 0.01 / travel


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def phase(t):
    ends = np.cumsum([CLOSE_S, LIFT_S, PULSE_S, REST_S, PULSE_S, REST_S])
    return PHASES[min(int(np.searchsorted(ends, t + 1e-9, side="right")), len(PHASES) - 1)]


def grasp(cfg, trial=Trial(), record=None, sink=None):
    """Zamyka szczęki, podnosi klocek, rozpędza i hamuje. Siła ściskania wynika z kontaktu.

    sink: opcjonalna lista na wiersze (czas, faza, nacisk, przesunięcie) z każdego kroku.
    """
    if cfg.tool.kind != "jenga":
        raise ValueError("Próba opisuje szczęki chwytaka Jenga")
    limit = jaw_force(cfg, trial.torque_ncm)
    surface, wood = trial.surface, SURFACES["drewno"]
    kg = trial.mass_g / 1000
    size = [0.075, trial.width_mm / 1000, 0.015]
    actuator = Servo(trial.response(cfg), servo(cfg, START_MM))
    goal = servo(cfg, trial.close_mm)
    with world() as b:
        b.setPhysicsEngineParameter(numSolverIterations=200, contactSlop=0)

        def shape(dims):
            return b.createCollisionShape(b.GEOM_BOX, halfExtents=(np.array(dims) / 2).tolist())

        table = b.createMultiBody(0, shape([1, 1, 0.02]), visual(b, [1, 1, 0.02], DARK), [0, 0, -0.01])
        block = b.createMultiBody(kg, shape(size), visual(b, size, WOOD), [0, trial.offset_mm / 1000, 0.0075])
        pad, look = shape(PAD), visual(b, PAD, TEAL)
        zero, ident = [[0, 0, 0]] * 3, [[0, 0, 0, 1]] * 3
        reach = PAD[1] / 2  # środek szczęki od powierzchni chwytu
        height = 0.002 + PAD[2] / 2
        hand = b.createMultiBody(
            baseMass=0, basePosition=[0, 0, height],
            linkMasses=[0.2, 0.02, 0.02],
            linkCollisionShapeIndices=[-1, pad, pad],
            linkVisualShapeIndices=[-1, look, look],
            linkPositions=[[0, 0, 0], [0, -reach, 0], [0, reach, 0]],
            linkOrientations=ident, linkInertialFramePositions=zero, linkInertialFrameOrientations=ident,
            linkParentIndices=[0, 1, 1],
            linkJointTypes=[b.JOINT_PRISMATIC] * 3,
            linkJointAxis=[[0, 0, 1], [0, -1, 0], [0, 1, 0]],
        )
        b.changeDynamics(table, -1, lateralFriction=SURFACES["stół"].friction, restitution=0)
        b.changeDynamics(block, -1, lateralFriction=wood.friction, restitution=0, linearDamping=0, angularDamping=0)
        for i in (1, 2):
            b.changeDynamics(hand, i, lateralFriction=surface.friction, restitution=0)
            b.setCollisionFilterPair(hand, table, i, -1, 0)
            if math.isfinite(surface.stiffness):
                b.changeDynamics(
                    hand, i, contactStiffness=surface.stiffness / 4, contactDamping=surface.damping / 4
                )
            b.resetJointState(hand, i, START_MM / 2000)
        b.setCollisionFilterPair(hand, hand, 1, 2, 0)

        total = CLOSE_S + LIFT_S + 2 * (PULSE_S + REST_S)
        anchor = None
        slip = peak = squeeze = squash = height_max = 0.0
        slipped = lost = None
        normals = [0.0, 0.0]
        for step in range(round(total / DT)):
            t = step * DT
            now = phase(t)
            angle = float(actuator.step(goal, DT))
            half = opening(cfg, angle) / 2000
            lift = LIFT_MM / 1000 * smooth((t - CLOSE_S) / LIFT_S)
            b.setJointMotorControl2(hand, 0, b.POSITION_CONTROL, targetPosition=lift, force=200)
            for i in (1, 2):
                b.setJointMotorControl2(
                    hand, i, b.POSITION_CONTROL, targetPosition=half, force=limit, positionGain=0.4, maxVelocity=1
                )
            push = trial.acceleration * ((now == "rozpędzanie") - (now == "hamowanie"))
            at = b.getBasePositionAndOrientation(block)[0]
            if push:
                b.applyExternalForce(block, -1, [-kg * push, 0, 0], at, b.WORLD_FRAME)
            b.stepSimulation()
            touching = [b.getContactPoints(block, hand, linkIndexB=i) for i in (1, 2)]
            normals = [sum(c[9] for c in points) for points in touching]
            place = np.array(b.getBasePositionAndOrientation(block)[0])
            moved = place - [0, 0, b.getJointState(hand, 0)[0]]
            peak = max(peak, *normals)
            if now == "zamykanie":
                anchor, squeeze = moved, min(normals)
                depths = [-1000 * c[8] for points in touching for c in points]
                squash = float(np.mean(depths)) if depths else 0.0
            elif lost is None:
                height_max = max(height_max, 1000 * (place[2] - 0.0075))
                # Ruch wzdłuż szczęk. Ugięcie okładzin działa w poprzek i nie jest poślizgiem.
                slip = max(slip, 1000 * math.hypot(moved[0] - anchor[0], moved[2] - anchor[2]))
                if slipped is None and slip > SLIP_MM:
                    slipped = t, now
                if not all(touching):
                    lost = t, now
            if sink is not None:
                sink.append((t, now, min(normals), slip))
            if record and step % 10 == 9:
                record(b, step, [0, 0, 0.05], 0.3, (min(normals), slip))
    mu = pair(surface, wood)
    capacity = 2 * mu * squeeze
    return dict(
        nacisk_N=squeeze,
        nacisk_limit_N=limit,
        szczyt_nacisku_N=peak,
        ugiecie_mm=max(0.0, squash),
        tarcie=mu,
        zapas_N=capacity - kg * math.hypot(G, trial.acceleration),
        uniesienie_mm=height_max,
        poslizg_mm=slip,
        poslizg_s=slipped and slipped[0],
        poslizg_faza=slipped[1] if slipped else "",
        utrata_s=lost and lost[0],
        utrzymany=slipped is None and lost is None,
    )


@dataclass(frozen=True)
class Spread:
    """Rozrzut losowanych parametrów. Odchylenia są założeniami."""

    mass_g: float = 1.0
    width_mm: float = 0.2
    offset_mm: float = 1.0
    torque: float = 0.15  # względnie
    pad_friction: float = 0.15  # względnie
    pad_stiffness: float = 0.3  # względnie
    delay_ms: float = 10.0
    lag_ms: float = 10.0
    deadband_deg: float = 0.3


def draw(trial, spread, seed, index):
    """Parametry próby numer index. Każda ma własny ciąg losowy, więc można ją powtórzyć osobno."""
    rng = np.random.default_rng([seed, index])
    noise = np.clip(rng.standard_normal(9), -2.5, 2.5)
    base = trial.surface

    def relative(value, share, n):
        return float(value * max(0.05, 1 + share * n))

    return replace(
        trial,
        mass_g=float(max(1, trial.mass_g + spread.mass_g * noise[0])),
        width_mm=float(np.clip(trial.width_mm + spread.width_mm * noise[1], 10, 35)),
        offset_mm=float(np.clip(trial.offset_mm + spread.offset_mm * noise[2], -5, 5)),
        torque_ncm=relative(trial.torque_ncm, spread.torque, noise[3]),
        pad_friction=min(2.0, relative(base.friction, spread.pad_friction, noise[4])),
        pad_stiffness=relative(base.stiffness, spread.pad_stiffness, noise[5]) if math.isfinite(base.stiffness) else 0.0,
        delay_ms=float(max(0, trial.delay_ms + spread.delay_ms * noise[6])),
        lag_ms=float(max(0, trial.lag_ms + spread.lag_ms * noise[7])),
        deadband_deg=float(max(0, trial.deadband_deg + spread.deadband_deg * noise[8])),
    )


def series(cfg, trial=Trial(), spread=Spread(), count=50, seed=0, cancelled=lambda: False):
    """Kolejne próby z wylosowanymi parametrami. Każdy wiersz ma komplet danych do powtórzenia."""
    if not 1 <= count <= 10000:
        raise ValueError("Liczba prób 1–10000")
    for index in range(count):
        if cancelled():
            raise InterruptedError("Anulowano")
        sample = draw(trial, spread, seed, index)
        yield dict(proba=index, ziarno=seed, **asdict(sample), **grasp(cfg, sample))

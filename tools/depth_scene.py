"""Rysowana scena RGB-D ze znaną prawdą. Zastępuje kamerę w testach i przykładzie."""

import math

import cv2
import numpy as np

from host import stand
from host.simulation.hardware_view import cube
from host.simulation.workbench import SHAPES, Obstacle
from host.vision.platform import MARKS, SIDE
from studio3.depth import Rig, Sensor

WOOD = (136, 196, 234)
GRAY = (34, 32, 30)  # ciemny przedmiot na ciemnym blacie, niewidoczny dla progu jasności
FLOOR = (27, 27, 27)


def look_down(x=142.5, y=0.0, z=850.0, tilt=(0.0, 0.0)):
    """Położenie koloru w układzie robota. Dłuższy bok obrazu leży wzdłuż osi Y."""
    turn = np.array([[0.0, -1, 0], [-1, 0, 0], [0, 0, -1]])  # +u to −Y, +v to −X
    small = cv2.Rodrigues(np.radians([tilt[0], tilt[1], 0.0]))[0]
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = small @ turn, (x, y, z)
    return pose


def rig():
    """Kolor 1280 × 720 i głębia 640 × 360 przesunięta o 15 mm. Parametry przykładowe."""
    shift = np.eye(4)
    shift[0, 3] = 15.0
    return Rig(
        Sensor((1280, 720), [[900, 0, 640], [0, 900, 360], [0, 0, 1]], np.zeros(5)),
        Sensor((640, 360), [[450, 0, 320], [0, 450, 180], [0, 0, 1]], np.zeros(5)),
        shift,
    )


def block(x, y, yaw, layer=0):
    return Obstacle(SHAPES[2], float(x), float(y), 15.0 * layer, 75, 25, 15, float(yaw))


def cast(sensor, pose, objects):
    """Głębia [mm] i numer trafionego przedmiotu w każdym pikselu: −1 blat, −2 płyta."""
    width, height = sensor.size
    u, v = np.meshgrid(np.arange(width), np.arange(height))
    m = sensor.matrix
    local = np.stack([(u - m[0, 2]) / m[0, 0], (v - m[1, 2]) / m[1, 1], np.ones(u.shape)], axis=-1)
    way, eye = local @ pose[:3, :3].T, pose[:3, 3]
    depth = np.where(way[..., 2] < -1e-9, -eye[2] / np.minimum(way[..., 2], -1e-9), np.inf)
    owner = np.full(u.shape, -1)
    for number, (center, axes, half) in [(-2, stand.BOX), *((i, o.box) for i, o in enumerate(objects))]:
        start, ray = (eye - center) @ axes, way @ axes
        with np.errstate(divide="ignore", invalid="ignore"):
            a, b = (-half - start) / ray, (half - start) / ray
        near, far = np.minimum(a, b).max(axis=-1), np.maximum(a, b).min(axis=-1)
        hit = (near <= far) & (near > 0) & (near < depth)
        depth, owner = np.where(hit, near, depth), np.where(hit, number, owner)
    return depth, owner, eye + way * np.where(np.isfinite(depth), depth, 0)[..., None]


def shoot(rig, pose, objects, *, seed=0, noise=0.0015, holes=0.02, light=1.0):
    """Obraz i głębia z szumem zależnym od odległości, brakami i rozmytymi krawędziami."""
    rng = np.random.default_rng(seed)
    _, owner, points = cast(rig.color, pose, objects)
    color = np.empty((*owner.shape, 3), np.float32)
    color[:] = FLOOR
    for _, (x, y), bgr, *_ in MARKS:
        near = (np.abs(points[..., :2] - (x, y)) <= SIDE / 2).all(axis=-1)
        color[near & (owner == -1)] = bgr
    color[owner == -2] = (60, 60, 60)
    for i, o in enumerate(objects):
        face = owner == i
        side = face & (points[..., 2] < o.z + o.height - 0.01)
        color[face] = WOOD if o.kind == SHAPES[2] else GRAY
        color[side] *= 0.6
    color = cv2.GaussianBlur(color * light, (0, 0), 0.7) + rng.normal(0, 2, color.shape)

    ideal = cast(rig.depth, pose @ rig.depth_to_color, objects)[0].astype(np.float32)
    depth = cv2.blur(ideal, (2, 2))  # punkty „w powietrzu” na krawędziach
    depth = depth + rng.normal(0, 1, depth.shape) * noise * depth
    depth[rng.random(depth.shape) < holes] = 0
    return np.clip(color, 0, 255).astype(np.uint8), depth


def example(count=6):
    """Klatki wspólnego zbioru: klocki na blacie i stosach oraz ciemne przeszkody."""
    frames = []
    for n in range(count):
        a = math.radians(-60 + 15 * n)
        low = [block(225 + 4 * n, -95, 20 * n), block(120 - 5 * n, 250, 90 + 10 * n)]
        stack = [block(270 - 5 * n, 95 + 3 * n, 30 + 12 * n, layer) for layer in range(1 + n % 3)]
        dark = Obstacle(SHAPES[0], 30.0, -270.0, 0.0, 50.0, 30.0, 40.0 + 20 * (n % 3), math.degrees(a))
        frames.append([*low, *stack, dark])
    return frames


def corners(o):
    """Rogi górnej powierzchni [mm]."""
    center, axes, half = o.box
    points = cube() * 2 * half @ axes.T + center
    return np.unique(np.round(points[points[..., 2] > center[2]].reshape(-1, 3), 6), axis=0)

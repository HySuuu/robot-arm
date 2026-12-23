"""Rysunki techniczne z siatek STL: rzut równoległy, bufor głębokości i krawędzie. Tylko NumPy i OpenCV."""

import cv2
import numpy as np

LIGHT = np.array([-0.35, -0.5, 0.79])
EDGE_DEG = 28.0


def view(azimuth, elevation):
    """Osie rysunku w układzie robota: w prawo, w górę i w stronę patrzącego."""
    a, e = np.radians([azimuth, elevation])
    back = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    right = np.array([-np.sin(a), np.cos(a), 0.0])
    return np.stack((right, np.cross(back, right), back))


def raster(triangles, owner, size):
    """Numer trójkąta widocznego w każdym pikselu i jego głębokość. Trójkąty są w pikselach, oś Z do widza."""
    w, h = size
    depth = np.full((h, w), -np.inf, np.float32)
    found = np.full((h, w), -1, np.int32)
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    low = np.clip(np.floor(triangles[:, :, :2].min(1)).astype(int), 0, [w, h])
    high = np.clip(np.ceil(triangles[:, :, :2].max(1)).astype(int) + 1, 0, [w, h])
    for i in np.flatnonzero((np.abs(area) > 1e-6) & (high > low).all(1)):
        (x0, y0), (x1, y1) = low[i], high[i]
        x = np.arange(x0, x1, dtype=np.float32)[None] + 0.5
        y = np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5
        u = ((b[i, 0] - x) * (c[i, 1] - y) - (b[i, 1] - y) * (c[i, 0] - x)) / area[i]
        v = ((c[i, 0] - x) * (a[i, 1] - y) - (c[i, 1] - y) * (a[i, 0] - x)) / area[i]
        t = 1 - u - v
        z = u * a[i, 2] + v * b[i, 2] + t * c[i, 2]
        box = depth[y0:y1, x0:x1]
        hit = (u >= -1e-4) & (v >= -1e-4) & (t >= -1e-4) & (z > box)
        box[hit] = z[hit]
        found[y0:y1, x0:x1][hit] = i
    return found, depth


def shaded(meshes, axes, scale, origin, size, oversample=2):
    """Obraz BGR na białym tle. meshes to lista (siatka N × 3 × 3, kolor BGR)."""
    size = tuple(oversample * v for v in size)
    points = [np.asarray(m, float).reshape(-1, 3, 3) for m, _ in meshes]
    owner = np.repeat(np.arange(len(points)), [len(p) for p in points])
    world = np.concatenate(points)
    normal = np.cross(world[:, 1] - world[:, 0], world[:, 2] - world[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    flat = (world @ axes.T) * [scale, -scale, scale] * oversample
    flat[:, :, :2] += np.asarray(origin) * oversample
    found, depth = raster(flat, owner, size)
    facing = np.where((normal @ axes[2])[:, None] < 0, -normal, normal)
    shade = 0.62 + 0.38 * np.clip(facing @ LIGHT, 0, 1)
    colors = np.array([c for _, c in meshes], float)[owner] * shade[:, None]
    image = np.full((size[1], size[0], 3), 255, np.uint8)
    seen = found >= 0
    image[seen] = np.clip(colors[found[seen]], 0, 255)
    edge = np.zeros(seen.shape, bool)
    part = np.where(seen, owner[found], -1)
    direction = np.where(seen[:, :, None], facing[found], 0).astype(np.float32)
    slope = np.abs(facing @ axes[2])[found]
    for axis in (0, 1):
        first = [slice(None)] * 2
        second = [slice(None)] * 2
        first[axis], second[axis] = slice(1, None), slice(None, -1)
        first, second = tuple(first), tuple(second)
        bent = (direction[first] * direction[second]).sum(2) < np.cos(np.radians(EDGE_DEG))
        with np.errstate(invalid="ignore"):
            step = np.abs(depth[first] - depth[second]) * np.minimum(slope[first], slope[second]) > 2.5
        both = seen[first] & seen[second]
        edge[first] |= (part[first] != part[second]) | (both & (bent | step))
    image[edge] = (60, 52, 46)
    return cv2.resize(image, None, fx=1 / oversample, fy=1 / oversample, interpolation=cv2.INTER_AREA)


def fit(points, axes, area):
    """Skala i początek rysunku, przy których punkty mieszczą się w polu (x, y, szerokość, wysokość)."""
    flat = np.asarray(points, float).reshape(-1, 3) @ axes[:2].T * [1, -1]
    low, high = flat.min(0), flat.max(0)
    x, y, w, h = area
    scale = min(w / (high[0] - low[0]), h / (high[1] - low[1]))
    return scale, np.array([x + w / 2, y + h / 2]) - scale * (low + high) / 2


def place(point, axes, scale, origin):
    x, y = axes[:2] @ np.asarray(point, float)
    return origin[0] + scale * x, origin[1] - scale * y

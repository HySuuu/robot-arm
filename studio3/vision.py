"""Camera plane in robot mm, 240 × 300 mm mat and 15 mm objects."""

from dataclasses import asdict, dataclass, replace
import json
import math

import cv2
import numpy as np

from host.simulation.assembly import assembly, overlap
from host.simulation.collision import box_contacts
from host.simulation.show import plan
from host.simulation.sorting import Move, pad_box, schedule
from host.simulation.tower import pose
from host.vision.exhibit import detect, rectify
from host.vision.sorting import example, scan

from .planner import Planner
from .planner import schedule as smooth


@dataclass
class Profile:
    size: tuple
    corners: list
    matrix: list | None = None
    distortion: list | None = None

    def validate(self, size):
        if tuple(self.size) != tuple(size):
            raise ValueError("Inna rozdzielczość niż w kalibracji.")
        if self.matrix is not None or self.distortion is not None:
            m = np.asarray(self.matrix, float)
            d = np.asarray(self.distortion, float)
            if (
                m.shape != (3, 3)
                or d.shape not in ((4,), (5,), (8,), (12,), (14,))
                or not np.isfinite(m).all()
                or not np.isfinite(d).all()
                or min(m[0, 0], m[1, 1]) <= 0
                or not np.allclose(m[2], [0, 0, 1])
            ):
                raise ValueError("Błędna kalibracja obiektywu.")

    def correct(self, frame):
        self.validate(frame.shape[1::-1])
        if self.matrix is None:
            return frame
        return cv2.undistort(frame, np.asarray(self.matrix, float), np.asarray(self.distortion, float))

    def dumps(self):
        return json.dumps(asdict(self), allow_nan=False, indent=2)

    @classmethod
    def loads(cls, s, frame):
        profile = cls(**json.loads(s))
        rectify(profile.correct(frame), profile.corners)
        return profile


def calibrate(images):
    """Use a 9x6 inner-corner board across at least six poses."""
    world = np.zeros((54, 3), np.float32)
    world[:, :2] = np.mgrid[:9, :6].T.reshape(-1, 2)
    points = []
    size = None
    for img in images:
        if size is None:
            size = img.shape[1::-1]
        if img.shape[1::-1] != size:
            raise ValueError("Zdjęcia muszą mieć identyczny rozmiar.")
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        ok, xy = cv2.findChessboardCorners(gray, (9, 6))
        if ok:
            xy = cv2.cornerSubPix(
                gray, xy, (5, 5), (-1, -1), (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
            )
            if all(np.mean(np.linalg.norm(xy - old, axis=-1)) > 3 for old in points):
                points.append(xy)
    if len(points) < 6:
        raise ValueError("Potrzeba co najmniej 6 różnych ujęć szachownicy 9 × 6 narożników wewnętrznych.")
    rms, m, d, _, _ = cv2.calibrateCamera([world] * len(points), points, size, None, None)
    if not np.isfinite(rms) or rms > 2:
        raise ValueError("Zbyt duży błąd reprojekcji. Zmień ujęcia szachownicy.")
    profile = Profile(size, [], m.tolist(), d.ravel().tolist())
    profile.validate(size)
    return profile, rms


def demo(jenga=False):
    frame, corners = example()
    if jenga:
        frame[:] = 27
        for x in [166, 360]:
            cv2.rectangle(frame, (x - 75, 468), (x + 75, 518), (136, 196, 234), -1)
    return frame, corners


def identify(image, corners, jenga, *, wide=False):
    if jenga:
        blocks, mat = detect(image, corners, annotate=False, wide=wide)
        return [b.obstacle() for b in blocks], mat
    return scan(image, corners, annotate=False, wide=wide)


class Tracker:
    """Predict centroids for short gaps. One observation may update only one track."""

    def __init__(self):
        self.tracks = {}
        self.next_id = 1

    def update(self, items):
        matches = []
        for key, (old, velocity, age) in self.tracks.items():
            for i, new in enumerate(items):
                if (old.kind, getattr(old, "color", None), getattr(old, "shape", None)) != (
                    new.kind,
                    getattr(new, "color", None),
                    getattr(new, "shape", None),
                ):
                    continue
                delta = np.array([new.x - old.x, new.y - old.y])
                distance = np.linalg.norm(delta - (age + 1) * velocity)
                if distance <= 26 + age * 6:
                    matches.append(
                        (distance + abs(new.length - old.length) + abs(new.width - old.width), key, i, delta)
                    )
        assigned = {}
        used = set()
        for _, key, i, delta in sorted(matches, key=lambda m: m[0]):
            if i in assigned or key in used:
                continue
            _, v, age = self.tracks[key]
            self.tracks[key] = (items[i], 0.35 * v + 0.65 * delta / (age + 1), 0)
            assigned[i] = key
            used.add(key)
        for key, (item, v, age) in list(self.tracks.items()):
            if key not in used:
                if age >= 4:
                    del self.tracks[key]
                else:
                    self.tracks[key] = (item, v, age + 1)
        for i, item in enumerate(items):
            if i not in assigned:
                assigned[i] = self.next_id
                self.tracks[self.next_id] = (item, np.zeros(2), 0)
                self.next_id += 1
        return sorted((assigned[i], item) for i, item in enumerate(items))


def grasp_points(item):
    # Pinch across the longer side; coordinates on the top-view silhouette.
    a = math.radians(item.yaw)
    v = np.array([math.cos(a), math.sin(a)]) * item.length / 2
    return np.array([item.x, item.y]) + np.array([-v, v])


def annotated(mat, tracks):
    out = mat.copy()
    h, w = mat.shape[:2]
    ox, oy = (30, 150) if w == 480 else (0, h // 4)
    if ox == 0:
        cv2.circle(out, (0, 2 * oy), 729, (65, 170, 110), 3)
        cv2.rectangle(out, (0, 2 * oy - 150), (150, 2 * oy + 150), (72, 72, 72), -1)

    def pixel(v):
        return tuple(np.rint([2 * (v[0] - ox), 2 * (oy - v[1])]).astype(int))

    # Overlay only after segmentation; ticks are in the calibrated robot frame.
    grid = out.copy()
    ink = (110, 128, 139)
    for x in range(50, ox + w // 2, 50):
        u = 2 * (x - ox)
        cv2.line(grid, (u, 0), (u, h - 1), ink, 1)
        cv2.putText(grid, str(x), (u + 3, 17), 0, 0.45, (74, 96, 109), 1, cv2.LINE_AA)
    for y in range(-(oy // 50) * 50, oy, 50):
        v = 2 * (oy - y)
        cv2.line(grid, (0, v), (w - 1, v), ink, 1)
        cv2.putText(grid, str(y), (3, v - 4), 0, 0.43, (74, 96, 109), 1, cv2.LINE_AA)
    cv2.addWeighted(grid, 0.55, out, 0.45, 0, out)
    for idx, obj in tracks:
        p, q = map(pixel, grasp_points(obj))
        center = pixel((obj.x, obj.y))
        cv2.line(out, p, q, (30, 35, 38), 2, cv2.LINE_AA)
        for point in (p, q):
            cv2.circle(out, point, 6, (0, 0, 0), -1)
            cv2.circle(out, point, 4, (50, 255, 235), -1)
        cv2.drawMarker(out, center, (255, 255, 255), cv2.MARKER_CROSS, 13, 2)
        x, y = center
        x, y = min(w - 50, max(3, x - 16)), max(22, min(y - int(obj.width), p[1], q[1]) - 17)
        cv2.rectangle(out, (x - 2, y - 18), (x + 37, y + 5), (35, 40, 44), -1)
        cv2.putText(out, f"#{idx}", (x, y), 0, 0.53, (165, 255, 209), 1, cv2.LINE_AA)
    return out


def stack(items, cfg):
    if not 1 <= len(items) <= 3:
        raise ValueError("Wybierz 1–3 rozdzielone klocki Jenga.")
    moves = []
    placed = []
    for i, src in enumerate(items):
        dst = replace(src, x=160.0, y=95.0, z=15.0 * i, yaw=0.0)
        others = placed + items[i + 1 :]
        if any(overlap(obj.box, other.box) for obj in [src, dst] for other in others):
            raise ValueError("Zajęty cel lub nakładanie klocków.")
        rows = [
            pose(cfg, obj, z, g, t)
            for obj, z, g, t in [
                (src, 65, 87, 2),
                (src, 3, 87, 1.3),
                (src, 3, 75, 0.7),
                (src, 65, 75, 1.3),
                (dst, 65, 75, 2.6),
                (dst, dst.z + 3, 75, 1.3),
                (dst, dst.z + 3, 87, 0.7),
                (dst, 65, 87, 1.3),
            ]
        ]
        if moves:
            rows.insert(0, moves[-1].rows[-1])
        moves.append(Move(src, dst, plan(rows, cfg), others, cfg))
        placed.append(dst)
    return moves


def automatic(items, cfg, mode, cancel=lambda: False):
    moves = stack(items, cfg) if mode == "stack" else schedule(items, cfg, mode == "shape")
    batches = []
    for index, move in enumerate(moves, 1):
        planner = Planner(cfg, move.others, 0, cancelled=cancel)
        path = smooth(planner, [row[1:] for row in move.rows], stop_at_nodes=True)
        batch = []
        for i, q, dt in path.samples:
            if cancel():
                raise InterruptedError("Anulowano")
            _, item = move.state(i + 1, q)
            parts = assembly(q, cfg)[0]
            # The planner already checked the static scene. Validate the moving load separately.
            if any(overlap(item.box, o.box) for o in move.others):
                raise ValueError(f"Element {index} • zajęta trasa ładunku.")
            collisions = box_contacts(parts, pad_box(item), "element", pads=True)
            if collisions:
                a, b = collisions[0]
                raise ValueError(f"Element {index} • możliwy kontakt {a} / {b}. Rozsuń przedmioty.")
            batch.append((q, dt, [*move.others, item], index))
        batches.append(batch)
    return batches


def playback(batches):
    for batch in batches:
        yield from batch


@dataclass(frozen=True)
class Held:
    item: object

    @property
    def box(self):
        return pad_box(self.item)

    @property
    def bgr(self):
        return getattr(self.item, "bgr", (52, 136, 224))

    def mesh(self):
        return self.item.mesh()

    def __call__(self, *_):
        return self.mesh()

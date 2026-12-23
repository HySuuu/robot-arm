"""Camera plane in robot mm, 240 × 300 mm mat and 15 mm objects."""

from dataclasses import asdict, dataclass, replace
import json
import math

import cv2
import numpy as np

from host.config import BLOCK
from host.config.tools import require
from host.simulation.assembly import assembly, overlap
from host.simulation.show import plan
from host.simulation.sorting import Move, pad_box, schedule
from host.simulation.tower import OPEN, Block, pose
from host.simulation.wires import SLACK
from host.stand import MAT, SIDE, TOWER
from host.vision.exhibit import detect, rectify
from host.vision.outlines import survey
from host.vision.sorting import example, scan

from .checker import CollisionError, Load
from .codes import Code
from .faults import Fault
from .planner import Planner
from .planner import schedule as smooth


@dataclass
class Profile:
    size: tuple
    corners: list
    matrix: list | None = None
    distortion: list | None = None
    camera_id: str = ""  # stały identyfikator urządzenia, pusty w starszych profilach
    camera_name: str = ""
    session: str = ""  # sesja kalibracji z archiwum

    def validate(self, size):
        if tuple(self.size) != tuple(size):
            saved, now = ("×".join(map(str, s)) for s in (self.size, size))
            raise Fault(Code.LENS_SIZE, saved=saved, now=now)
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
                raise Fault(Code.LENS_INVALID)

    def correct(self, frame):
        self.validate(frame.shape[1::-1])
        if self.matrix is None:
            return frame
        return cv2.undistort(frame, np.asarray(self.matrix, float), np.asarray(self.distortion, float))

    def dumps(self):
        data = {k: v for k, v in asdict(self).items() if v != ""}
        return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)

    @classmethod
    def loads(cls, s, frame):
        profile = cls(**json.loads(s))
        rectify(profile.correct(frame), profile.corners)
        return profile


def image_file(path):
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise Fault(Code.PICTURE_UNREADABLE)
    return img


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
            raise Fault(Code.LENS_PHOTO_SIZES)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        ok, xy = cv2.findChessboardCorners(gray, (9, 6))
        if ok:
            xy = cv2.cornerSubPix(
                gray, xy, (5, 5), (-1, -1), (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
            )
            if all(np.mean(np.linalg.norm(xy - old, axis=-1)) > 3 for old in points):
                points.append(xy)
    if len(points) < 6:
        raise Fault(Code.LENS_FEW_PHOTOS)
    rms, m, d, _, _ = cv2.calibrateCamera([world] * len(points), points, size, None, None)
    if not np.isfinite(rms) or rms > 2:
        raise Fault(Code.LENS_ERROR)
    profile = Profile(size, [], m.tolist(), d.ravel().tolist())
    profile.validate(size)
    return profile, rms


def demo(jenga=False):
    frame, corners = example()
    if jenga:
        frame[:] = 27
        for x in [70, 180]:
            cv2.rectangle(frame, (x - 25, 405), (x + 25, 555), (136, 196, 234), -1)
    return frame, corners


def identify(image, corners, jenga, *, wide=False, size=BLOCK):
    if jenga:
        blocks, mat = detect(image, corners, annotate=False, wide=wide, size=size)
        return [b.obstacle() for b in blocks], mat
    return scan(image, corners, annotate=False, wide=wide)


def inspect(image, corners, jenga, *, wide=False, size=BLOCK):
    """Jak identify, ale dzieli stykające się klocki i osobno podaje niepewne obrysy."""
    if not jenga:
        # scan odrzuca cały obraz, gdy któregoś konturu nie rozpozna.
        items, mat = scan(image, corners, annotate=False, wide=wide)
        return items, [], mat
    faces, doubts, mat = survey(image, corners, wide=wide, size=size)
    return [Block(f.x, f.y, f.yaw, size=size).obstacle() for f in faces], doubts, mat


def mark_doubts(image, doubts):
    ox, oy = MAT if image.shape[1] == 480 else (0, image.shape[0] // 4)
    for d in doubts:
        center = 2 * (d.x - ox), 2 * (oy - d.y)
        points = np.rint(cv2.boxPoints((center, (2 * d.length, 2 * d.width), -d.yaw))).astype(np.int32)
        cv2.polylines(image, [points], True, (40, 60, 235), 3, cv2.LINE_AA)
        cv2.putText(image, "?", tuple(int(v) for v in np.add(center, (-8, 10))), 0, 1, (40, 60, 235), 3, cv2.LINE_AA)
    return image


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
    ox, oy = MAT if w == 480 else (0, h // 4)
    if ox == 0:
        cv2.circle(out, (0, 2 * oy), 734, (65, 170, 110), 3)
        cv2.rectangle(out, (0, 2 * oy - SIDE), (SIDE, 2 * oy + SIDE), (72, 72, 72), -1)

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
        dst = replace(src, x=float(TOWER[0]), y=float(TOWER[1]), z=src.height * i, yaw=0.0)
        others = placed + items[i + 1 :]
        if any(overlap(obj.box, other.box) for obj in [src, dst] for other in others):
            raise ValueError("Zajęty cel lub nakładanie klocków.")
        rows = [
            pose(cfg, obj, z, src.length + g, t)
            for obj, z, g, t in [
                (src, 65, OPEN, 2),
                (src, 3, OPEN, 1.3),
                (src, 3, 0, 0.7),
                (src, 65, 0, 1.3),
                (dst, 65, 0, 2.6),
                (dst, dst.z + 3, 0, 1.3),
                (dst, dst.z + 3, OPEN, 0.7),
                (dst, 65, OPEN, 1.3),
            ]
        ]
        if moves:
            rows.insert(0, moves[-1].rows[-1])
        moves.append(Move(src, dst, plan(rows, cfg), others, cfg))
        placed.append(dst)
    return moves


def loads(move, rows, cfg):
    """Element leży, a od zamknięcia do otwarcia szczęk porusza się z nimi."""
    start = len(rows) - 8
    grasp = rows[start + 2]
    parts, tip, _ = assembly(grasp, cfg)
    held = Load.grasp(pad_box(move.state(start + 3, grasp)[1]), parts, tip)
    before, after = Load.rest(pad_box(move.source)), Load.rest(pad_box(move.target))
    return [before] * (start + 2) + [held] * 3 + [after] * 2


def automatic(items, cfg, mode, cancel=lambda: False):
    require(cfg.tool, "sortowanie")
    moves = stack(items, cfg) if mode == "stack" else schedule(items, cfg, mode == "shape")
    batches = []
    for index, move in enumerate(moves, 1):
        planner = Planner(cfg, move.others, 0, cancelled=cancel, tooling=True, slack=SLACK)
        rows = [row[1:] for row in move.rows]
        try:
            path = smooth(planner, rows, stop_at_nodes=True, loads=loads(move, rows, cfg))
        except CollisionError as exc:
            detail = exc.conflict.text()
            text = f"Element {index} • {detail}. Rozsuń przedmioty."
            raise CollisionError(text, exc.conflict, exc.samples, exc.objects) from exc
        batch = []
        for i, q, dt in path.samples:
            _, item = move.state(i + 1, q)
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

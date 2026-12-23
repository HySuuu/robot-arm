"""Gesty pokazu i pomiar prostokątnych klocków na kontrastowej macie."""

import cv2
import numpy as np

from host.config import BLOCK
from host.motion.mapping import fingers_up
from host.simulation.tower import Block
from host.stand import MAT, SIDE


def classify(points):
    if points is None or points.shape != (21, 3) or not np.isfinite(points).all():
        return ""
    up = fingers_up(points)
    palm = np.linalg.norm(points[9, :2] - points[0, :2])
    if palm < 0.025:
        return ""
    if np.linalg.norm(points[4, :2] - points[8, :2]) < 0.24 * palm and all(up[1:]):
        return "PINCETA"
    if up == [True, True, False, False]:
        return "V"
    if not any(up) and points[4, 1] < points[3, 1] - 0.22 * palm and points[4, 1] < points[9, 1]:
        return "KCIUK"
    return ""


class Gate:
    """Pojedyncza akcja po przytrzymaniu, z odblokowaniem po zwolnieniu."""

    def __init__(self):
        self.name = ""
        self.since = self.last = 0
        self.fired = False

    def update(self, name, now):
        if name != self.name or now - self.last > 0.25:
            self.name = name
            self.since = now
            self.fired = False
        self.last = now
        if name and not self.fired and now - self.since >= 0.55:
            self.fired = True
            return name
        return ""


def rectify(image, corners, *, wide=False):
    """Narożniki LT, RT, RB, LB. Pole X=180..420, Y=150..-150 mm na blacie."""
    src = np.asarray(corners, np.float32)
    if (
        src.shape != (4, 2)
        or not np.isfinite(src).all()
        # Przy mapie ze znaczników mata wystaje poza pole kamery, a rogi są wyliczone.
        or not wide
        and ((src < 0).any() or (src > image.shape[1::-1]).any())
        or not cv2.isContourConvex(src)
        or cv2.contourArea(src, oriented=True) < 2500
    ):
        raise ValueError("Kliknij cztery narożniki od lewego górnego zgodnie z ruchem wskazówek zegara.")
    dst = np.float32([[0, 0], [480, 0], [480, 600], [0, 600]])
    if wide:
        from .platform import RADIUS

        n = RADIUS * 2
        dst += (2 * MAT[0], n - 300)
        mat = cv2.warpPerspective(image, cv2.getPerspectiveTransform(src, dst), (n, 2 * n))
        mat[n - SIDE : n + SIDE + 1, :SIDE] = 30  # płyta, obudowa i wyłącznik
        for y in (40, 2 * n - 40):
            cv2.rectangle(mat, (n - 70, y - 30), (n - 10, y + 30), (30, 30, 30), -1)
    else:
        mat = cv2.warpPerspective(image, cv2.getPerspectiveTransform(src, dst), (480, 600))
    return mat


def detect(image, corners, *, annotate=True, wide=False, size=BLOCK):
    mat = rectify(image, corners, wide=wide)
    ox, oy = (0, mat.shape[0] / 4) if wide else MAT
    gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    blocks = []
    for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        (x, y), (w, h), angle = cv2.minAreaRect(contour)
        small, large = sorted([w, h])
        if not (abs(small - 2 * size.width_mm) <= 8 and abs(large - 2 * size.length_mm) <= 12 and cv2.contourArea(contour) > 0.88 * w * h):
            continue
        box = cv2.boxPoints(((x, y), (w, h), angle))
        if box.min() < 1 or box[:, 0].max() > mat.shape[1] - 2 or box[:, 1].max() > mat.shape[0] - 2:
            continue
        yaw = (-(angle if w >= h else angle + 90)) % 180
        blocks.append(Block(ox + x / 2, oy - y / 2, yaw, size=size))
    blocks.sort(key=lambda b: (b.y, b.x))
    if not annotate:
        return blocks, mat
    for i, b in enumerate(blocks, 1):
        cv2.putText(mat, str(i), (round(2 * b.x - 2 * ox), round(2 * oy - 2 * b.y)), 0, 0.7, (0, 0, 230), 2)
    return blocks, mat


def classify_open(hand):
    points = np.array([[p.x, p.y, p.z] for p in hand])
    return (
        points.shape == (21, 3)
        and np.isfinite(points).all()
        and np.linalg.norm(points[9, :2] - points[0, :2]) >= 0.025
        and all(fingers_up(points))
    )


def pinch_preview(proc, raw, cfg):
    from dataclasses import replace

    from host.motion.mapping import gripper_mm_to_deg
    from host.serial_link.protocol import format_frame

    span = np.linalg.norm(raw[4, :2] - raw[8, :2]) / max(0.025, np.linalg.norm(raw[9, :2] - raw[0, :2]))
    g = cfg.gripper
    gap = g.w_min + (g.w_max - g.w_min) * float(np.clip((span - 0.1) / 1.1, 0, 1))
    angles = list(proc.angles)
    angles[5] = cfg.joints[5].clamp(gripper_mm_to_deg(gap, gripper_cfg=g))
    return replace(
        proc,
        angles=angles,
        grip_mm=gap,
        packet=format_frame(angles, limits=cfg.joint_limits, precise=cfg.serial.precise_angles),
    )

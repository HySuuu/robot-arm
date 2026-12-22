"""Camera observations are evidence on a plane, never commands to the robot."""

from math import hypot

import cv2
import numpy as np

from host.vision.platform import MARKS, SIDE

FIELD = np.float32([[30, 150], [270, 150], [270, -150], [30, -150]])


def locate(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    centers = []
    contours = []
    for name, _, _color, lo, hi in MARKS:
        mask = cv2.inRange(hsv, (lo, 95, 85), (hi, 255, 255))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        candidates = []
        for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            if cv2.contourArea(contour) < 64:
                continue
            poly = cv2.approxPolyDP(contour, 0.035 * cv2.arcLength(contour, True), True)
            if len(poly) != 4 or not cv2.isContourConvex(poly):
                continue
            points = poly[:, 0].astype(float)
            edges = np.linalg.norm(np.roll(points, 1, axis=0) - points, axis=1)
            if edges.max() > 2.2 * edges.min():
                continue
            if points.min() < 1 or (points >= np.array(frame.shape[1::-1]) - 1).any():
                continue
            # Diagonal intersection remains the centre after a perspective transform.
            a, b, c, d = np.column_stack([points, np.ones(4)])
            v = np.cross(np.cross(a, c), np.cross(b, d))
            if abs(v[2]) > 1e-6:
                candidates.append((v[:2] / v[2], points))
        if len(candidates) != 1:
            raise ValueError(f"Znacznik {name} • znaleziono {len(candidates)}, wymagany jeden.")
        center, poly = candidates[0]
        centers.append(center)
        contours.append(poly)
    src = np.float32(centers)
    if (
        not cv2.isContourConvex(src)
        or cv2.contourArea(src, oriented=True) < 0.05 * frame.shape[0] * frame.shape[1]
    ):
        raise ValueError("Sprawdź kolejność kolorów, odbicie i wielkość platformy w kadrze.")
    world = np.float32([m[1] for m in MARKS])
    matrix = cv2.getPerspectiveTransform(src, world)
    # Validate all 16 corners against the known side length, independently of centre fit.
    check = cv2.perspectiveTransform(np.float32(contours), matrix)
    if np.max(np.abs(np.abs(check - world[:, None, :]) - SIDE / 2)) > SIDE * 0.23:
        raise ValueError("Kwadraty nie pasują do wymiarów platformy.")
    return cv2.perspectiveTransform(FIELD[None], np.linalg.inv(matrix))[0].tolist()


def angle_delta(a, b):
    if getattr(a, "shape", None) == "koło":
        return 0.0
    period = 90 if getattr(a, "shape", None) == "kwadrat" else 180
    return abs((a.yaw - b.yaw + period / 2) % period - period / 2)


def same(a, b):
    return (a.kind, getattr(a, "color", None), getattr(a, "shape", None)) == (
        b.kind,
        getattr(b, "color", None),
        getattr(b, "shape", None),
    ) and max(abs(a.length - b.length), abs(a.width - b.width)) < 4


def distance(a, b):
    return hypot(a.x - b.x, a.y - b.y)


def changed(before, after):
    current = dict(after)
    return len(before) != len(after) or any(
        key not in current
        or not same(obj, current[key])
        or distance(obj, current[key]) > 5
        or angle_delta(obj, current[key]) > 8
        for key, obj in before
    )


class Observer:
    def __init__(self):
        self.reference = []
        self.goal = None
        self.hits = 0
        self.scatter = 0

    def remember(self, tracks, target, goal):
        self.reference = list(tracks)
        self.target = target
        self.goal = goal
        self.hits = self.scatter = 0

    def update(self, tracks, jenga):
        if not self.reference:
            return ""
        obj = dict(self.reference)[self.target]
        source = any(same(obj, item) and distance(obj, item) < 10 for _, item in tracks)
        matches = [
            item
            for _, item in tracks
            if same(obj, item) and hypot(item.x - self.goal[0], item.y - self.goal[1]) < 10
        ]
        unique = sum(same(obj, item) for _, item in self.reference) == 1
        verified = not source and unique and len(matches) == 1 and len(tracks) == len(self.reference)
        self.hits = self.hits + 1 if verified else 0
        scattered = (
            jenga
            and len(tracks) > len(self.reference)
            and any(distance(obj, item) > 35 for _, item in tracks)
        )
        self.scatter = self.scatter + 1 if scattered else 0
        if self.scatter >= 3:
            return "Możliwe rozsypanie stosu • sprawdź obraz"
        if self.hits >= 3:
            return "Przeniesienie zgodne z celem w 3 klatkach"
        if not source:
            return "Brak potwierdzenia przeniesienia • sprawdź cel lub zasłonięcie"
        return "Zmiana pozycji lub kąta" if changed(self.reference, tracks) else "Pozycje stabilne"


def retry(items, cfg, mode, cancel, plan):
    """Retry a failed simulation once with a different pickup order."""
    try:
        return plan(items, cfg, mode, cancel), False
    except ValueError:
        if len(items) < 2 or cancel():
            raise
        return plan(list(reversed(items)), cfg, mode, cancel), True


def board_demo(jenga=False):
    from host.vision.platform import HEIGHT, LEFT, TOP, WIDTH

    from .vision import demo

    img = np.full((2 * HEIGHT, 2 * WIDTH, 3), 27 if jenga else 225, np.uint8)
    x, y = 2 * (30 - LEFT), 2 * (TOP - 150)
    img[y : y + 600, x : x + 480] = demo(jenga)[0]
    for _, (x, y), color, _, _ in MARKS:
        u, v = 2 * (x - LEFT), 2 * (TOP - y)
        cv2.rectangle(img, (u - SIDE, v - SIDE), (u + SIDE, v + SIDE), color, -1)
    return img

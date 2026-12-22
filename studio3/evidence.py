"""Planar parallax and conservative visual evidence for one Jenga transfer."""

from dataclasses import replace
from math import hypot, isfinite

import cv2
import numpy as np

from .watch import FIELD, angle_delta, distance, same


def plane(corners, camera, z=15.0):
    """Project the reference field at height z through a fixed pinhole camera."""
    if camera is None:
        return corners
    cx, cy, h = camera
    if not all(map(isfinite, (cx, cy, h, z))) or not 0 <= z < h:
        raise ValueError("Kamera musi znajdować się nad mierzoną powierzchnią.")
    center = np.float32([cx, cy])
    apparent = center + (FIELD - center) * np.float32(h / (h - z))
    matrix = cv2.getPerspectiveTransform(FIELD, np.float32(corners))
    return cv2.perspectiveTransform(apparent[None], matrix)[0].tolist()


def reproject(item, camera, top):
    if camera is None:
        return item
    x, y, h = camera
    scale = (h - top) / (h - 15)
    return replace(item, x=x + (item.x - x) * scale, y=y + (item.y - y) * scale)


def obstructed(before, after):
    if before.shape != after.shape:
        return True
    # Images at 2 px/mm. One visible 75 x 25 mm face covers about 7500 px.
    delta = cv2.absdiff(before, after).max(axis=2)
    mask = cv2.morphologyEx((delta > 48).astype("uint8"), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    return any(area > 11500 or (max(w, h) > 195 and area > 2200) for _, _, w, h, area in stats[1:])


class Evidence:
    def __init__(self, tracks, key, goal, yaw, top, camera, mat):
        self.items = dict(tracks)
        self.key = key
        self.source = self.items[key]
        self.goal = goal
        self.yaw = yaw
        self.top = top
        self.camera = camera
        self.baseline = mat.copy()
        self.reset()
        if top not in (15, 30, 45) or (top != 15 and camera is None):
            raise ValueError("Dla wyższej warstwy ustaw pozycję kamery.")
        if any(hypot(obj.x - goal[0], obj.y - goal[1]) < 10 for obj in self.items.values()):
            raise ValueError("Wybierz wolny cel odległy od źródła.")

    def reset(self):
        self.state = "niepewny"
        self.count = 0
        self.last = None
        self.candidate = None

    def update_blocked(self, mat, stamp):
        if obstructed(self.baseline, mat):
            self.reset()
            self.last = stamp
            self.state = "zasłonięcie"
            return True
        return False

    def update(self, tracks, mat, stamp, *, checked=False):
        if self.last is not None and stamp <= self.last:
            return self.state
        if self.last is not None and stamp - self.last > 1:
            self.reset()
        self.last = stamp
        if not checked and obstructed(self.baseline, mat):
            self.count = 0
            self.state = "zasłonięcie"
            return self.state
        left = list(tracks)
        for key, old in self.items.items():
            if key == self.key:
                continue
            matches = [
                i
                for i, (_, obj) in enumerate(left)
                if same(old, obj) and distance(old, obj) <= 5 and angle_delta(old, obj) <= 8
            ]
            if len(matches) != 1:
                left = []
                break
            left.pop(matches[0])
        status = "niepewny"
        if len(left) == 1 and same(self.source, left[0][1]):
            obj = left[0][1]
            corrected = reproject(obj, self.camera, self.top)
            if distance(obj, self.source) <= 5 and angle_delta(obj, self.source) <= 8:
                status = "źródło"
            elif (
                distance(obj, self.source) >= 10
                and hypot(corrected.x - self.goal[0], corrected.y - self.goal[1]) <= 8
            ):
                status = "cel" if abs((corrected.yaw - self.yaw + 90) % 180 - 90) <= 8 else "obrót"
        self.count = self.count + 1 if status == self.candidate else 1
        self.candidate = status
        self.state = status if self.count >= 3 else "niepewny"
        return self.state

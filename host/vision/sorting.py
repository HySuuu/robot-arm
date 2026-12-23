"""Segmentacja znaczników na neutralnej macie 240 × 300 mm."""

from dataclasses import dataclass

import cv2
import numpy as np

from host.simulation.workbench import SHAPES, Obstacle
from host.stand import MAT
from host.vision.exhibit import rectify

COLORS = ("czerwony", "zielony", "niebieski")
SHAPES_2D = ("koło", "kwadrat", "prostokąt")
PALETTE = ((53, 65, 225), (74, 183, 65), (230, 114, 39))


@dataclass(frozen=True)
class Item(Obstacle):
    color: str
    shape: str

    @property
    def bgr(self):
        return PALETTE[COLORS.index(self.color)]

    def __call__(self, tip, axes):
        return self.mesh()


def example():
    img = np.full((600, 480, 3), 225, np.uint8)
    cv2.rectangle(img, (44, 474), (96, 526), PALETTE[2], -1)
    cv2.circle(img, (170, 500), 26, PALETTE[0], -1)
    cv2.rectangle(img, (228, 478), (312, 522), PALETTE[1], -1)
    return img, [[0, 0], [480, 0], [480, 600], [0, 600]]


RANGE = "Obiekt poza zakresem 12–50 mm lub przy krawędzi maty."


def figure(c):
    """Kształt, środek, wymiary i kąt figury z obrysu w pikselach maty."""
    (x, y), (w, h), angle = cv2.minAreaRect(c)
    small, large = sorted((w, h))
    if not 24 <= small <= large <= 100:
        raise ValueError(RANGE)
    area = cv2.contourArea(c)
    perimeter = cv2.arcLength(c, True)
    fill = area / (w * h)
    yaw = (-(angle if w >= h else angle + 90)) % 180
    if len(cv2.approxPolyDP(c, 0.025 * perimeter, True)) == 4 and fill >= 0.90:
        return SHAPES_2D[1 if large / small < 1.12 else 2], x, y, large, small, yaw
    if 4 * np.pi * area / perimeter**2 > 0.78 and large / small < 1.1 and 0.71 < fill < 0.85:
        size = 2 * cv2.minEnclosingCircle(c)[1]
        return SHAPES_2D[0], x, y, size, size, 0.0
    raise ValueError("Nieznany kontur. Rozdziel przedmioty i sprawdź oświetlenie.")


def parts(binary, contour):
    """Dzieli figury stykające się rogiem lub łukiem w przewężeniu plamy (watershed)."""
    x, y, w, h = cv2.boundingRect(contour)
    blob = np.zeros((h + 4, w + 4), np.uint8)
    cv2.drawContours(blob, [contour], -1, 255, -1, offset=(2 - x, 2 - y))
    depth = cv2.distanceTransform(blob, cv2.DIST_L2, 5)
    count, seeds = cv2.connectedComponents((depth > 0.6 * depth.max()).astype(np.uint8))
    if count < 3:
        return []
    markers = np.where(blob == 0, count, seeds).astype(np.int32)
    cv2.watershed(cv2.cvtColor(blob, cv2.COLOR_GRAY2BGR), markers)
    found = []
    for i in range(1, count):
        # Linia podziału ma 1 px i zabiera brzeg figury.
        piece = cv2.dilate((markers == i).astype(np.uint8), np.ones((3, 3), np.uint8)) & (blob > 0)
        outline = max(cv2.findContours(piece, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
        found.append(outline + np.array([x - 2, y - 2], np.int32))
    return found


def scan(image, corners, *, annotate=True, wide=False):
    mat = rectify(image, corners, wide=wide)
    ox, oy = (0, mat.shape[0] / 4) if wide else MAT
    hue, sat, value = cv2.split(cv2.cvtColor(mat, cv2.COLOR_BGR2HSV))
    objects = []
    for color, mask in zip(
        COLORS, ((hue <= 10) | (hue >= 170), (hue >= 36) & (hue <= 85), (hue >= 95) & (hue <= 135))
    ):
        binary = ((sat >= 90) & (value >= 60) & mask).astype(np.uint8)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        for c in cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            if cv2.contourArea(c) < 300:
                continue
            if c.min() < 2 or c[:, :, 0].max() > mat.shape[1] - 3 or c[:, :, 1].max() > mat.shape[0] - 3:
                raise ValueError(RANGE)
            try:
                found = [figure(c)]
            except ValueError:
                found = [figure(part) for part in parts(binary, c)]
                if len(found) < 2:
                    raise
            for shape, x, y, large, small, yaw in found:
                kind = SHAPES[int(shape == SHAPES_2D[0])]
                objects.append(
                    Item(kind, ox + x / 2, oy - y / 2, 0, large / 2, small / 2, 15, yaw, color, shape)
                )
    objects.sort(key=lambda obj: (obj.x, obj.y))
    if not annotate:
        return objects, mat
    for i, obj in enumerate(objects, 1):
        cv2.putText(
            mat,
            str(i),
            (round(2 * obj.x - 2 * ox - 10), round(2 * oy + 10 - 2 * obj.y)),
            0,
            0.8,
            (0, 0, 0),
            2,
        )
    return objects, mat

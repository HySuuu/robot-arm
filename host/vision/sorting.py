"""Segmentacja znaczników na neutralnej macie 240 × 300 mm."""

from dataclasses import dataclass

import cv2
import numpy as np

from host.simulation.workbench import SHAPES, Obstacle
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
    cv2.rectangle(img, (134, 474), (186, 526), PALETTE[2], -1)
    cv2.circle(img, (290, 500), 26, PALETTE[0], -1)
    cv2.rectangle(img, (360, 478), (444, 522), PALETTE[1], -1)
    return img, [[0, 0], [480, 0], [480, 600], [0, 600]]


def scan(image, corners, *, annotate=True, wide=False):
    mat = rectify(image, corners, wide=wide)
    ox, oy = (0, mat.shape[0] / 4) if wide else (30, 150)
    hue, sat, value = cv2.split(cv2.cvtColor(mat, cv2.COLOR_BGR2HSV))
    objects = []
    for color, mask in zip(
        COLORS, ((hue <= 10) | (hue >= 170), (hue >= 36) & (hue <= 85), (hue >= 95) & (hue <= 135))
    ):
        binary = ((sat >= 90) & (value >= 60) & mask).astype(np.uint8)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        for c in cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            area = cv2.contourArea(c)
            if area < 300:
                continue
            (x, y), (w, h), angle = cv2.minAreaRect(c)
            small, large = sorted((w, h))
            if (
                not (24 <= small <= large <= 100)
                or c.min() < 2
                or c[:, :, 0].max() > mat.shape[1] - 3
                or c[:, :, 1].max() > mat.shape[0] - 3
            ):
                raise ValueError("Obiekt poza zakresem 12–50 mm lub przy krawędzi maty.")
            perimeter = cv2.arcLength(c, True)
            fill = area / (w * h)
            yaw = (-(angle if w >= h else angle + 90)) % 180
            if len(cv2.approxPolyDP(c, 0.025 * perimeter, True)) == 4 and fill >= 0.90:
                shape = SHAPES_2D[1 if large / small < 1.12 else 2]
            elif 4 * np.pi * area / perimeter**2 > 0.78 and large / small < 1.1 and 0.71 < fill < 0.85:
                shape = SHAPES_2D[0]
                small = large = 2 * cv2.minEnclosingCircle(c)[1]
                yaw = 0.0
            else:
                raise ValueError("Nieznany kontur. Rozdziel przedmioty i sprawdź oświetlenie.")
            objects.append(
                Item(
                    SHAPES[int(shape == SHAPES_2D[0])],
                    ox + x / 2,
                    oy - y / 2,
                    0,
                    large / 2,
                    small / 2,
                    15,
                    yaw,
                    color,
                    shape,
                )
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

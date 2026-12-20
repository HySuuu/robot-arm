"""Statyka poziomych klocków Jenga o równych masach. Wymiary w mm."""

import cv2
import numpy as np


def footprint(block):
    return cv2.boxPoints(((float(block.x), float(block.y)), (75.0, 25.0), float(block.yaw)))


def contact(a, b):
    area, corners = cv2.intersectConvexConvex(footprint(a), footprint(b))
    return corners if area > 0.01 else None


def margin(blocks):
    """Najmniejsza odległość środka masy od krawędzi podparcia."""
    result = float("inf")
    for z in sorted({b.z for b in blocks}):
        layer = [b for b in blocks if b.z == z]
        lower = [b for b in blocks if b.z == z - 15]
        above = [b for b in blocks if b.z >= z]
        patches = []
        for i, b in enumerate(layer):
            if any(contact(b, c) is not None for c in layer[:i]):
                return -float("inf")
            pieces = [footprint(b)] if z == 0 else [p for c in lower if (p := contact(b, c)) is not None]
            if not pieces:
                return -float("inf")
            hull = cv2.convexHull(np.vstack(pieces))
            result = min(result, cv2.pointPolygonTest(hull, (float(b.x), float(b.y)), True))
            patches.extend(pieces)
        center = np.mean([(b.x, b.y) for b in above], axis=0)
        result = min(result, cv2.pointPolygonTest(cv2.convexHull(np.vstack(patches)), tuple(center), True))
    return result

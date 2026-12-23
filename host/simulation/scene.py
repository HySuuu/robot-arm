"""Model geometryczny ramienia i rzut ortograficzny w milimetrach."""

import cv2
import numpy as np

from host.config.fitting import opening
from host.ik import forward_kinematics_from_servos
from host.simulation.camera import SCREEN, basis


def geometry(angles, cfg):
    pose = forward_kinematics_from_servos(angles, cfg.kinematics)
    yaw, roll, pitch = np.deg2rad([angles[0] - 90, angles[4] - 90, pose.gripper_pitch_deg])
    radial = np.array([np.cos(yaw), np.sin(yaw), 0])
    up = np.array([0.0, 0.0, 1.0])
    points = np.array(
        [r * radial + z * up for r, z in [(0, 0), pose.shoulder, pose.elbow, pose.wrist, pose.tip]]
    )
    forward = radial * np.cos(pitch) + up * np.sin(pitch)
    side = np.cross(up, radial) * np.cos(roll) + (up * np.cos(pitch) - radial * np.sin(pitch)) * np.sin(roll)
    _, y, z = cfg.tool.offset
    if y or z:
        points[-1] += y * side + z * np.cross(forward, side)
    width = opening(cfg, angles[5])
    ends = points[-1] + np.outer([-width / 2, width / 2], side)
    return points, ends, ends - 25 * forward


def render(angles, cfg, azimuth=35, elevation=24, trail=()):
    points, ends, roots = geometry(angles, cfg)
    right, up, _ = basis(azimuth - SCREEN, elevation)
    screen = np.stack((right, -up))
    img = np.full((640, 860, 3), (30, 24, 17), np.uint8)

    def xy(p):
        return tuple(np.rint([430, 320] + 0.83 * (screen @ (np.asarray(p) - [0, 0, 110]))).astype(int))

    def line(p, q, color, w=1):
        cv2.line(img, xy(p), xy(q), color, w, cv2.LINE_AA)

    for i in range(-350, 351, 50):
        line([i, -350, 0], [i, 350, 0], (55, 46, 35))
        line([-350, i, 0], [350, i, 0], (55, 46, 35))
    for label, v, c in zip("XYZ", np.eye(3) * 90, [(95, 110, 255), (140, 215, 85), (255, 160, 70)]):
        line([0, 0, 0], v, c, 2)
        cv2.putText(img, label, xy(v), 0, 0.45, c, 1, cv2.LINE_AA)
    for p, q in zip(trail, trail[1:]):
        line(p, q, (125, 158, 62), 2)
    mint = (177, 230, 73)
    for i, (p, q) in enumerate(zip(points, points[1:])):
        w = [36, 21, 17, 8][i]
        line(p, q, (22, 16, 10), w + 5)
        line(p, q, (140, 112, 83) if i == 0 else (228, 211, 194), w)
        cv2.circle(img, xy(p), w // 2 + 4, (89, 69, 46), -1, cv2.LINE_AA)
        cv2.circle(img, xy(p), w // 3, mint, -1, cv2.LINE_AA)
    line(*roots, mint, 6)
    for p, q in zip(roots, ends):
        line(p, q, mint, 5)
    x, y, z = points[-1]
    cv2.putText(img, "ROBOT ARM    /    3D", (24, 36), 0, 0.62, mint, 2, cv2.LINE_AA)
    cv2.putText(
        img,
        f"XYZ   {x:.0f}   {y:.0f}   {z:.0f} mm       Chwyt   {np.linalg.norm(ends[1] - ends[0]):.1f} mm",
        (24, 610),
        0,
        0.58,
        (235, 227, 217),
        1,
        cv2.LINE_AA,
    )
    return img

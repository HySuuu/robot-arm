"""Montaż binarnych STL zgodny z ramie_robota.scad. Jednostki w mm."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from host.config.models import MOUNT_MM, TOOL_MM
from host.ik import forward_kinematics_from_servos
from host.simulation.collision import box_contacts
from host.simulation.hardware_view import hardware

STL = Path(__file__).resolve().parents[2] / "hardware/stl"
# Odległość od osi nadgarstka do końca szczęk według GRIP_X + TIP.
TOOL = TOOL_MM


def rotation(axis, angle):
    i, j = (axis + 1) % 3, (axis + 2) % 3
    a = np.radians(angle)
    c, s = np.cos(a), np.sin(a)
    m = np.eye(3)
    m[i, i] = m[j, j] = c
    m[i, j], m[j, i] = -s, s
    return m


@lru_cache(maxsize=16)
def mesh(name):
    path = STL / (name + ".stl")
    data = path.read_bytes()
    n = int.from_bytes(data[80:84], "little")
    if n == 0 or len(data) != 84 + 50 * n:
        raise ValueError(f"Niepoprawny binarny STL: {path.name}")
    triangles = np.frombuffer(data, dtype="<3f4,(3,3)<f4,<u2", offset=84)["f1"].copy()
    if not np.isfinite(triangles).all():
        raise ValueError(f"Błędne współrzędne: {path.name}")
    return triangles


class Parts(dict):
    def __init__(self):
        super().__init__()
        self.bounds = {}


@lru_cache(maxsize=16)
def local_box(name):
    vertices = mesh(name).reshape(-1, 3)
    lo, hi = vertices.min(0), vertices.max(0)
    return (lo + hi) / 2, (hi - lo) / 2


def overlap(first, second):
    """Test 15 osi rozdzielających dla dwóch obróconych prostopadłościanów."""
    a, u, ru = first
    b, v, rv = second
    axes = np.vstack([u.T, v.T, np.cross(u.T[:, None, :], v.T[None, :, :]).reshape(-1, 3)])
    axes = axes[np.linalg.norm(axes, axis=1) > 1e-8]
    spans = np.abs(axes @ u) @ ru + np.abs(axes @ v) @ rv
    return bool(np.all(np.abs(axes @ (a - b)) < spans - 1e-7 * np.linalg.norm(axes, axis=1)))


def assembly(angles, cfg):
    if cfg.kinematics.l_tool_mm != TOOL_MM:
        raise ValueError("Dołączone STL wymagają kinematics.l_tool_mm = 162 mm.")
    pose = forward_kinematics_from_servos(angles, cfg.kinematics)
    base = rotation(2, angles[0] - 90)
    g = cfg.gripper
    width = np.clip(g.w_center + (angles[5] - 90) * g.mm_per_deg * g.direction, g.w_min, g.w_max)
    shift = (width - 5) / 2
    parts = Parts()

    def add(name, origin, axes, offset=(0, 0, 0), turn=None, tag=None):
        mat = axes if turn is None else axes @ turn
        xyz = np.asarray(origin) + axes @ offset
        center, radius = local_box(name)
        parts.bounds[tag or name] = xyz + mat @ center, mat, radius
        parts[tag or name] = (mesh(name) @ mat.T + xyz).astype(np.float32)

    add("podstawa_dol", [0, 0, 0], np.eye(3))
    add("podstawa_pokrywa", [0, 0, 52], np.eye(3))
    add("obrotnica", [0, 0, pose.shoulder[1] - 39], base)
    joints = [pose.shoulder, pose.elbow, pose.wrist]
    pitches = [pose.theta1_deg, pose.theta1_deg + pose.theta2_deg, pose.gripper_pitch_deg]
    links = []
    for i, name in enumerate(["ramie", "przedramie", "nadgarstek"]):
        r, z = joints[i]
        origin = base @ [r, 0, z]
        axes = base @ rotation(1, -pitches[i])
        links.append((origin, axes))
        add(name, origin, axes, [0, 0, -17])
        add("czop_lozysko" if i == 0 else "czop", origin, axes, [0, -40.8, 0], rotation(0, -90), f"czop{i}")
    gripper = axes @ rotation(0, angles[4] - 90)
    mount = origin + gripper[:, 0] * MOUNT_MM
    add("chwytak_baza", mount, gripper, [0, 0, -7])
    add("zebatka", mount, gripper, [32, 0, 9], rotation(2, -np.degrees(shift / 15)))
    add("listwa_przednia", mount, gripper, [0, -shift, 21], rotation(0, 180))
    add("listwa_tylna", mount, gripper, [0, shift, 13])
    for sign, suffix in [(-1, "przednia"), (1, "tylna")]:
        add("szczeka_" + suffix, mount, gripper, [0, sign * (shift + 10.5), 0], rotation(0, sign * 90))
    parts.frames = base, links, gripper, gripper @ rotation(2, -np.degrees(shift / 15))
    return parts, origin + gripper[:, 0] * cfg.kinematics.l_tool_mm, width


def contacts(parts):
    """Przecięcia ze stołem oraz przybliżony test AABB i OBB nieprzyległych zespołów."""
    boxes = {}
    groups = {
        "podstawa_dol": 0,
        "podstawa_pokrywa": 0,
        "obrotnica": 1,
        "ramie": 2,
        "przedramie": 3,
        "nadgarstek": 4,
    }
    pairs = []
    for name, tris in parts.items():
        vertices = tris.reshape(-1, 3)
        low, high = vertices.min(0), vertices.max(0)
        level = groups.get(name, 5)
        if name.startswith("czop"):
            level = int(name[-1]) + 2
        if low[2] < -0.01:
            pairs.append((name, "stol"))
        for other, (lo, hi, group) in boxes.items():
            if abs(level - group) < 2:
                continue
            if np.all(np.minimum(high, hi) > np.maximum(low, lo)) and overlap(
                parts.bounds[name], parts.bounds[other]
            ):
                pairs.append((name, other))
        boxes[name] = low, high, level
    return pairs


@lru_cache(maxsize=4)
def reach(cfg_kin, limits):
    # Próbki końcówki w szerokim zakresie kątów, bez odrzucania kolizji własnych.
    yaw, a, b, c = np.meshgrid(*(np.linspace(*limit, n) for limit, n in zip(limits, [21, 14, 14, 9])))
    k = cfg_kin
    yaw = np.radians(yaw - 90)
    a = np.radians((a - k.shoulder_zero_deg) / k.shoulder_sign)
    b = a + np.radians((b - k.elbow_zero_deg) / k.elbow_sign)
    c = b + np.radians((c - k.wrist_zero_deg) / k.wrist_sign)
    r = k.l1_mm * np.cos(a) + k.l2_mm * np.cos(b) + k.l_tool_mm * np.cos(c)
    z = k.z_base_mm + k.l1_mm * np.sin(a) + k.l2_mm * np.sin(b) + k.l_tool_mm * np.sin(c)
    return np.stack((r * np.cos(yaw), r * np.sin(yaw), z), axis=-1)[z >= 0]


def split_depth(triangles, palette, step):
    batches = []
    for _ in range(6):
        deep = np.ptp(triangles[:, :, 2], axis=1) > step
        if not deep.any():
            break
        batches.append((triangles[~deep], palette[~deep]))
        t = triangles[deep]
        i = np.arange(len(t))
        j = np.argmax(np.abs(t[:, :, 2] - np.roll(t[:, :, 2], -1, axis=1)), axis=1)
        a, b, c = t[i, j], t[i, (j + 1) % 3], t[i, (j + 2) % 3]
        mid = (a + b) * 0.5
        triangles = np.concatenate([np.stack((a, mid, c), 1), np.stack((mid, b, c), 1)])
        palette = np.tile(palette[deep], (2, 1))
    batches.append((triangles, palette))
    return np.concatenate([x for x, _ in batches]), np.concatenate([y for _, y in batches])


def risks(parts, items, brick=None):
    pairs = contacts(parts)
    for i, obj in enumerate(items, 1):
        name = f"SC{i}"
        pairs.extend(box_contacts(parts, obj.box, name))
        if brick is not None and overlap(brick, obj.box):
            pairs.append(("klocek", name))
    return pairs


def draw_model(
    angles,
    cfg,
    azimuth=35,
    elevation=24,
    zoom=1,
    cloud=False,
    trail=(),
    equipment=True,
    wires=True,
    focus=False,
    prop=None,
    objects=(),
):
    parts, tip, width = assembly(angles, cfg)
    pairs = risks(parts, objects, getattr(prop, "box", None))
    if hasattr(prop, "box"):
        pairs.extend(box_contacts(parts, prop.box, "klocek", pads=True))
    danger = {p for pair in pairs for p in pair}
    a, e = np.radians([azimuth, elevation])
    x = np.array([np.cos(a), np.sin(a), 0])
    y = np.array([np.sin(a) * np.sin(e), -np.cos(a) * np.sin(e), -np.cos(e)])
    view = np.stack((x, y, -np.cross(x, y)), axis=1).astype(np.float32)
    center = np.array([430, 327, 0], np.float32)
    scale = (3.4 if focus else 0.88) * zoom
    pivot = np.array([0, 0, 130 if equipment else 155], np.float32)
    if focus:
        pivot = (parts.frames[1][-1][0] + parts.frames[2][:, 0] * 68).astype(np.float32)

    def project(p):
        return ((np.asarray(p, np.float32) - pivot) @ view) * scale + center

    img = np.full((640, 860, 3), (30, 21, 15), np.uint8)
    floor = -23 if equipment else 0
    for i in range(-450, 451, 50):
        for row in [[[i, -450, floor], [i, 450, floor]], [[-450, i, floor], [450, i, floor]]]:
            u, v = project(row).astype(int)[:, :2]
            cv2.line(img, tuple(u), tuple(v), (53, 40, 30), 1, cv2.LINE_AA)
    if cloud:
        samples = reach(cfg.kinematics, tuple(tuple(limit) for limit in cfg.joint_limits[:4]))
        u, v = project(samples).astype(int)[:, :2].T
        ok = (u >= 0) & (u < 860) & (v > 45) & (v < 575)
        img[v[ok], u[ok]] = (95, 78, 40)
    if len(trail) > 1:
        cv2.polylines(img, [project(trail)[:, :2].astype(np.int32)], False, (150, 178, 45), 2)
    faces, colors = [], []
    extras = hardware(parts.frames, wires) if equipment else {}
    for i, obj in enumerate(objects, 1):
        wood = [(100, 177, 235), (75, 141, 207), (114, 195, 249)]
        color = wood[(i + int(obj.z / 15)) % 3] if obj.kind == "Klocek Jenga" else (218, 154, 82)
        extras[f"SC{i}"] = (obj.mesh(), color)
    if prop is not None:
        extras = {**extras, "klocek": (prop(tip, parts.frames[2]), (64, 170, 248))}
    for name, tri in list(parts.items()) + [(key, val[0]) for key, val in extras.items()]:
        q = project(tri)
        if focus:
            q = q[
                (q[:, :, 0].max(1) >= 0)
                & (q[:, :, 0].min(1) < 860)
                & (q[:, :, 1].max(1) >= 0)
                & (q[:, :, 1].min(1) < 640)
            ]
        if not len(q):
            continue
        n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
        keep = n[:, 2] < -0.03
        n = n[keep]
        n /= np.linalg.norm(n, axis=1)[:, None]
        shade = 0.45 + 0.55 * np.maximum(0, n @ [-0.32, 0.63, -0.70])
        color = (245, 220, 193)
        if name.startswith(("podstawa", "czop")):
            color = (165, 133, 100)
        if name.startswith(("szczeka", "obrotnica", "zebatka", "listwa")):
            color = (170, 240, 56)
        if name in extras:
            color = extras[name][1]
        if name in danger:
            color = (75, 96, 255)
        faces.append(q[keep])
        colors.append(shade[:, None] * color)
    triangles = np.concatenate(faces)
    # Długie ściany nie powinny zasłaniać bliższych detali na końcach trójkąta.
    palette = np.concatenate(colors)
    triangles, palette = split_depth(triangles, palette, 20 if not focus else 32)
    order = triangles[:, :, 2].mean(1).argsort()
    polys = np.ascontiguousarray(np.rint(triangles[order, :, :2] * 4), dtype=np.int32)
    palette = palette[order].astype(int).tolist()
    for poly, color in zip(polys, palette):
        cv2.fillConvexPoly(img, poly, color, shift=2)
    cv2.rectangle(img, (0, 0), (860, 48), (30, 21, 15), -1)
    cv2.rectangle(img, (0, 575), (860, 640), (30, 21, 15), -1)
    mint = (170, 240, 56)
    cv2.putText(img, "ROBOT ARM    /    STL     +     XYZ  [mm]", (22, 31), 0, 0.56, mint, 1, cv2.LINE_AA)
    cv2.putText(
        img,
        f"X {tip[0]:.1f}     Y {tip[1]:.1f}     Z {tip[2]:.1f}      |      Chwyt {width:.1f} mm",
        (20, 600),
        0,
        0.55,
        (245, 230, 215),
        1,
        cv2.LINE_AA,
    )
    msg = "Ryzyko: " + " / ".join(pairs[0]) + f"   ({len(pairs)})" if pairs else "Brak ostrzezen modelu"
    cv2.putText(img, msg, (20, 625), 0, 0.5, (80, 110, 255) if pairs else mint, 1, cv2.LINE_AA)
    return img, pairs

"""Montaż binarnych STL zgodny z ramie_robota.scad. Jednostki w mm."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from host.config.fitting import finger_angle, opening
from host.config.models import ARM_MM, FOREARM_MM, MOUNT_MM, TOOL_MM
from host.config.tools import FINGER_DEG
from host.ik import forward_kinematics_from_servos
from host.simulation.camera import SCREEN, basis
from host.simulation.collision import box_contacts, mesh_hits_box
from host.simulation.hardware_view import cable, cube, hardware
from host.simulation.pairs import EXTRA, excluded, group
from host.stand import BOX, NAME, THICK

STL = Path(__file__).resolve().parents[2] / "hardware/stl"
# Odległość od osi nadgarstka do końca szczęk według GRIP_X + adapter R2 + TIP.
TOOL = TOOL_MM
# Spód jaskółczego ogona od osi nadgarstka: płyta adaptera opiera się o gniazdo (60 + 12 − 5,45 mm).
SEAT_MM = 66.55
# Nazwa prostopadłościanu z wymiarami, np. „bryla:10x20x5”, używana jak nazwa pliku STL.
SOLID = "bryla:"


def rotation(axis, angle):
    i, j = (axis + 1) % 3, (axis + 2) % 3
    a = np.radians(angle)
    c, s = np.cos(a), np.sin(a)
    m = np.eye(3)
    m[i, i] = m[j, j] = c
    m[i, j], m[j, i] = -s, s
    return m


@lru_cache(maxsize=64)
def mesh(name):
    if name.startswith(SOLID):
        return (cube() * list(map(float, name.removeprefix(SOLID).split("x")))).astype(np.float32)
    path = STL / (name + ".stl")
    data = path.read_bytes()
    n = int.from_bytes(data[80:84], "little")
    if n == 0 or len(data) != 84 + 50 * n:
        raise ValueError(f"Niepoprawny binarny STL: {path.name}")
    triangles = np.frombuffer(data, dtype="<3f4,(3,3)<f4,<u2", offset=84)["f1"].copy()
    if not np.isfinite(triangles).all():
        raise ValueError(f"Błędne współrzędne: {path.name}")
    return triangles


class Frames(tuple):
    """Układy podstawy, ogniw, chwytaka i zębatki oraz kąt palców narzędzia adaptacyjnego."""

    finger = None


class Parts(dict):
    def __init__(self):
        super().__init__()
        self.bounds = {}
        self.poses = {}  # plik STL, obrót i przesunięcie każdej części
        self.spans = {}

    def span(self, name):
        """Granice osiowe części, liczone raz na pozycję."""
        if name not in self.spans:
            self.spans[name] = limits(self[name])
        return self.spans[name]


@lru_cache(maxsize=64)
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


def assembly(angles, cfg, finger_deg=None):
    k = cfg.kinematics
    if (k.l1_mm, k.l2_mm, k.l_tool_mm) != (ARM_MM, FOREARM_MM, cfg.tool.offset[0]):
        raise ValueError(f"Dołączone STL wymagają {ARM_MM:g}, {FOREARM_MM:g} i {cfg.tool.offset[0]:g} mm.")
    view = finger_deg is not None  # podgląd palców bez zmiany profilu
    if cfg.tool.kind == "adaptacyjny" and not view:
        finger_deg = finger_angle(cfg, angles[5])
    pose = forward_kinematics_from_servos(angles, cfg.kinematics)
    base = rotation(2, angles[0] - 90)
    width = opening(cfg, angles[5])
    shift = (width - 5) / 2
    parts = Parts()

    def add(name, origin, axes, offset=(0, 0, 0), turn=None, tag=None):
        mat = axes if turn is None else axes @ turn
        xyz = np.asarray(origin) + axes @ offset
        center, radius = local_box(name)
        parts.bounds[tag or name] = xyz + mat @ center, mat, radius
        parts.poses[tag or name] = name, mat, xyz
        # Obliczenia w float32 są kilka razy szybsze, a błąd zaokrągleń nie przekracza 0,001 mm.
        points = mesh(name).reshape(-1, 3) @ mat.T.astype(np.float32) + xyz.astype(np.float32)
        parts[tag or name] = points.reshape(-1, 3, 3)

    add("podstawa_dol", [0, 0, THICK], np.eye(3))
    add("podstawa_pokrywa", [0, 0, THICK + 52], np.eye(3))
    add("obrotnica", [0, 0, pose.shoulder[1] - 39], base)
    for support in ("wspornik_A", "wspornik_B"):
        add(support, [0, 0, pose.shoulder[1] - 30], base)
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
    # R2: oś Z wydruku gniazda wzdłuż chwytaka. Położenia do weryfikacji na wydruku.
    socket = gripper @ rotation(1, 90)
    add("gniazdo_nadgarstka", origin, socket, [-21, -22, 60])
    add("pokretlo_blokady", origin, socket, [30, 0, SEAT_MM + 9.95])
    for box in cfg.tool.boxes:
        add(SOLID + "x".join(map(str, box.size_mm)), origin, gripper, box.center_mm, tag=EXTRA + box.name)
    tip = origin + gripper[:, 0] * cfg.kinematics.l_tool_mm
    if any(cfg.tool.offset[1:]):
        tip = origin + gripper @ cfg.tool.offset
    if finger_deg is not None:
        if not 0 <= finger_deg <= FINGER_DEG:
            raise ValueError(f"Kąt palców poza zakresem 0–{FINGER_DEG:g}°")
        body = origin + gripper[:, 0] * SEAT_MM
        add("korpus_adaptacyjny", body, socket)
        # Osie kół co 40 mm. Stopki utrzymujemy równolegle.
        for sign, finger, pad in [(-1, "napedowy", "A"), (1, "bierny", "B")]:
            hinge = body + gripper @ [44.1, sign * 20, -20.4]
            joint = gripper @ rotation(2, sign * finger_deg)
            add("palec_" + finger, hinge, joint, [0, 0, -4])
            end = hinge + joint[:, 0] * 47
            add("stopka_" + pad, end, gripper, [0, 0, -7.6])
        gap = 8 + 94 * np.sin(np.radians(finger_deg))
        parts.frames = Frames((base, links, gripper, gripper))
        parts.frames.finger = finger_deg
        if view:
            tip = body + gripper @ [44.1 + 47 * np.cos(np.radians(finger_deg)), 0, -20.4]
        return parts, tip, gap
    # Ucho adaptera leży na uchu gniazda, dlatego adapter jest obrócony o 180° względem wydruku.
    add("adapter_Jenga", origin, socket, [37.5, 21, SEAT_MM], rotation(2, 180))
    add("chwytak_baza", mount, gripper, [0, 0, -7])
    add("zebatka", mount, gripper, [32, 0, 9], rotation(2, -np.degrees(shift / 15)))
    add("listwa_przednia", mount, gripper, [0, -shift, 21], rotation(0, 180))
    add("listwa_tylna", mount, gripper, [0, shift, 13])
    for sign, suffix in [(-1, "przednia"), (1, "tylna")]:
        add("szczeka_" + suffix, mount, gripper, [0, sign * (shift + 10.5), 0], rotation(0, sign * 90))
    parts.frames = Frames((base, links, gripper, gripper @ rotation(2, -np.degrees(shift / 15))))
    return parts, tip, width


def limits(tris):
    """Granice siatki. Ciągły bufor na oś jest kilka razy szybszy od redukcji N × 3."""
    axes = np.ascontiguousarray(tris.reshape(-1, 3).T)
    return axes.min(1), axes.max(1)


def plate_contacts(parts):
    """Ruchome części, które wchodzą w płytę podstawy."""
    near = [n for n in parts if group(n) > 0 and parts.span(n)[0][2] < THICK]
    return [(n, NAME) for n in near if mesh_hits_box(parts[n], BOX)]


def contacts(parts, plate=True):
    """Przecięcia ze stołem i płytą oraz przybliżony test AABB i OBB par spoza macierzy wykluczeń."""
    boxes = {}
    pairs = []
    for name in parts:
        low, high = parts.span(name)
        if low[2] < -0.01:
            pairs.append((name, "stol"))
        for other, (lo, hi) in boxes.items():
            if excluded(name, other):
                continue
            if np.all(np.minimum(high, hi) > np.maximum(low, lo)) and overlap(
                parts.bounds[name], parts.bounds[other]
            ):
                pairs.append((name, other))
        boxes[name] = low, high
    return pairs + plate_contacts(parts) if plate else pairs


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
    if brick is not None and overlap(brick, BOX):
        pairs.append(("klocek", NAME))
    for i, obj in enumerate(items, 1):
        name = f"SC{i}"
        pairs.extend(box_contacts(parts, obj.box, name))
        if brick is not None and overlap(brick, obj.box):
            pairs.append(("klocek", name))
    return pairs


def spring_meshes(frames):
    base, links, _, _ = frames
    shoulder, arm = links[0]
    t = np.linspace(0, 1, 101)[:, None]
    phase = 2 * np.pi * 16 * t
    rod = shoulder + 125 * arm[:, 0]
    axis = base[:, 1]
    result = {"pret": (cable([rod - 75 * axis, rod + 75 * axis], 2), (179, 179, 179))}
    for side in (-1, 1):
        a = shoulder + base @ [-15, 66 * side, 34]
        b = rod + 66 * side * axis
        normal = np.cross(axis, b - a)
        normal /= np.linalg.norm(normal)
        coil = a + t * (b - a) + 4 * (np.cos(phase) * axis + np.sin(phase) * normal)
        result[f"sprezyna{side}"] = (cable([a, *coil, b], 0.4, subdivisions=1), (54, 188, 254))
        result[f"os{side}"] = (cable([a - side * 16 * axis, a + side * 9 * axis], 2), (180, 180, 180))
    return result


def placement(parts, azimuth, elevation, zoom=1, focus=False, equipment=True):
    """Przekształcenie 3 × 4 z mm robota do pikseli obrazu 860 × 640. Trzecia oś rośnie w stronę kamery."""
    right, up, back = basis(azimuth - SCREEN, elevation)
    view = np.stack((right, -up, back), axis=1).astype(np.float32)
    center = np.array([430, 327, 0], np.float32)
    scale = (3.4 if focus else 0.65) * zoom
    pivot = np.array([0, 0, 130 if equipment else 155], np.float32)
    if focus:
        pivot = (parts.frames[1][-1][0] + parts.frames[2][:, 0] * 110).astype(np.float32)
    return np.column_stack((view.T * scale, center - pivot @ view * scale)).astype(np.float32)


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
    finger_deg=None,
    path=(),
    blocked=False,
    zones=False,
    marks=(),
    chosen=None,
):
    """``marks`` to pary (siatka, kolor BGR) bez udziału w kontroli kontaktów. chosen to zaznaczona część."""
    parts, tip, width = assembly(angles, cfg, finger_deg)
    pairs = risks(parts, objects, getattr(prop, "box", None))
    if hasattr(prop, "box"):
        pairs.extend(box_contacts(parts, prop.box, "klocek", pads=True))
    danger = {p for pair in pairs for p in pair}
    transform = placement(parts, azimuth, elevation, zoom, focus, equipment)

    def project(p):
        values = np.asarray(p, np.float32)
        return cv2.transform(values.reshape(-1, 1, 3), transform).reshape(values.shape)

    img = cv2.rectangle(np.empty((640, 860, 3), np.uint8), (0, 0), (859, 639), (30, 21, 15), -1)
    floor = 0
    for i in range(-450, 451, 50):
        for row in [[[i, -450, floor], [i, 450, floor]], [[-450, i, floor], [450, i, floor]]]:
            u, v = project(row).astype(int)[:, :2]
            cv2.line(img, tuple(u), tuple(v), (53, 40, 30), 1, cv2.LINE_AA)
    if zones:
        overlay = img.copy()
        for obj in objects:
            outline = cv2.convexHull(project(obj.mesh().reshape(-1, 3))[:, :2].astype(np.int32))
            cv2.fillConvexPoly(overlay, outline, (60, 86, 230))
            cv2.polylines(overlay, [outline], True, (56, 108, 255), 9, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.42, img, 0.58, 0, img)
    if cloud:
        samples = reach(cfg.kinematics, tuple(tuple(limit) for limit in cfg.joint_limits[:4]))
        u, v = project(samples).astype(int)[:, :2].T
        ok = (u >= 0) & (u < 860) & (v > 45) & (v < 575)
        img[v[ok], u[ok]] = (95, 78, 40)
    if len(trail) > 1:
        cv2.polylines(img, [project(trail)[:, :2].astype(np.int32)], False, (150, 178, 45), 2)
    faces, colors = [], []
    extras = hardware(parts.frames, wires and finger_deg is None, finger_deg) if equipment else {}
    extras.update(spring_meshes(parts.frames))
    for i, obj in enumerate(objects, 1):
        wood = [(100, 177, 235), (75, 141, 207), (114, 195, 249)]
        color = wood[(i + round(obj.z / obj.height)) % 3] if obj.kind == "Klocek Jenga" else (218, 154, 82)
        extras[f"SC{i}"] = (obj.mesh(), getattr(obj, "bgr", color))
    extras.update({f"znacznik{i}": mark for i, mark in enumerate(marks)})
    if prop is not None:
        extras = {**extras, "klocek": (prop(tip, parts.frames[2]), getattr(prop, "bgr", (64, 170, 248)))}
    for name, tri in list(parts.items()) + [(key, val[0]) for key, val in extras.items()]:
        q = project(tri)
        if focus or zoom > 1.8:
            q = q[
                (q[:, :, 0].max(1) >= 0)
                & (q[:, :, 0].min(1) < 860)
                & (q[:, :, 1].max(1) >= 0)
                & (q[:, :, 1].min(1) < 640)
            ]
        if not len(q):
            continue
        color = (245, 220, 193)
        if name.startswith(("podstawa", "czop")):
            color = (165, 133, 100)
        if name.startswith(("szczeka", "obrotnica", "zebatka", "listwa", "stopka", "palec")):
            color = (170, 240, 56)
        if name in ("ramie", "przedramie"):
            color = (236, 183, 83)
        if name.startswith(("wspornik", "adapter", "gniazdo")):
            color = (82, 174, 241)
        if name in extras:
            color = extras[name][1]
        if name in danger:
            color = (75, 96, 255)
        if name == chosen:
            color = (18, 133, 255)
        faces.append(q)
        colors.append(color)
    # Wspólny bufor normalnych dla wszystkich części.
    tri = np.concatenate(faces)
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    keep = normals[:, 2] < -0.03
    triangles = tri[keep]
    n = normals[keep]
    n /= np.linalg.norm(n, axis=1)[:, None]
    light = np.maximum(0, 0.34 * n[:, 0] + 0.53 * n[:, 1] - 0.77 * n[:, 2])
    rim = np.maximum(0, -0.87 * n[:, 0] - 0.48 * n[:, 1])
    shade = 0.39 + 0.55 * light + 0.22 * rim
    base_colors = np.repeat(np.asarray(colors, np.float32), [len(f) for f in faces], axis=0)[keep]
    palette = np.minimum(255, base_colors * shade[:, None] + (35 * light**16)[:, None])
    triangles, palette = split_depth(triangles, palette, 20 if not focus else 32)
    order = triangles[:, :, 2].mean(1).argsort()
    polys = np.ascontiguousarray(np.rint(triangles[order, :, :2] * 4), dtype=np.int32)
    palette = palette[order].astype(int).tolist()
    for poly, color in zip(polys, palette):
        cv2.fillConvexPoly(img, poly, color, shift=2)
    if len(path):
        pts = project(path)[:, :2].astype(np.int32)
        color = (70, 79, 255) if blocked else (216, 239, 60)
        cv2.polylines(img, [pts], False, (24, 24, 24), 5, cv2.LINE_AA)
        cv2.polylines(img, [pts], False, color, 2, cv2.LINE_AA)
        cv2.drawMarker(img, tuple(pts[-1]), color, cv2.MARKER_CROSS, 24, 2, cv2.LINE_AA)
        cv2.circle(img, tuple(pts[-1]), 8, color, 2, cv2.LINE_AA)
    if zones:
        for i, obj in enumerate(objects, 1):
            xy = tuple(project(obj.box[0])[:2].astype(int))
            cv2.drawMarker(img, xy, (60, 113, 255), cv2.MARKER_DIAMOND, 20, 2)
            cv2.putText(img, f"SC{i}", (xy[0] + 12, xy[1]), 0, 0.42, (100, 165, 255), 1, cv2.LINE_AA)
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
    msg = "Ryzyko: " + " / ".join(pairs[0]) + f"   ({len(pairs)})" if pairs else "Brak wykrytej kolizji"
    if blocked and len(path):
        msg = "STOP   /   Ryzyko kontaktu na planowanej trasie"
    cv2.putText(
        img,
        msg,
        (20, 625),
        0,
        0.5,
        (80, 110, 255) if pairs or (blocked and len(path)) else mint,
        1,
        cv2.LINE_AA,
    )
    return img, pairs

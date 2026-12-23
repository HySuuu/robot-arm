"""Rozdzielanie stykających się klocków i blokada planu przy niepewnym obrysie. Obrazy rysuje test."""

import math

import cv2
import numpy as np
import pytest

from host.config import load_config
from host.stand import MAT
from host.vision import outlines
from host.vision.outlines import read
from host.vision.sorting import example, scan

from .codes import Code
from .faults import Fault
from .messages import text
from .scattered import demo_scattered
from .session import TOWER, VisionSession
from .watch import board_demo


def outline(x, y, yaw, scale=1.0):
    return cv2.boxPoints(((2 * (x - MAT[0]), 2 * (MAT[1] - y)), (150 * scale, 50 * scale), -yaw))


def mat(blocks, *, dark=30, light=(136, 196, 234), noise=3, blur=1.0, seed=0, scale=1.0):
    image = np.full((600, 480, 3), dark, np.uint8)
    for block in blocks:
        points = np.rint(outline(*block, scale) * 16).astype(np.int32)
        cv2.fillConvexPoly(image, points, light, cv2.LINE_AA, 4)
    image = cv2.GaussianBlur(image, (0, 0), blur)
    noise = np.random.default_rng(seed).normal(0, noise, image.shape)
    return np.clip(image + noise, 0, 255).astype(np.uint8)


def errors(faces, blocks):
    """Dla każdego wykrycia: błąd środka, kąta i numer klocka."""
    result = []
    for f in faces:
        result.append(
            min((math.hypot(f.x - x, f.y - y), abs((f.yaw - a + 90) % 180 - 90), i) for i, (x, y, a) in enumerate(blocks))
        )
    return result


@pytest.mark.parametrize("scale", [1.0, 1.03])
@pytest.mark.parametrize(
    "blocks",
    [
        [(300, 0, 0), (300, 25, 0)],
        [(260, 0, 0), (335, 0, 0)],
        [(300, 0, 0), (300, 50, 90)],
        [(260, 0, 0), (310, 25, 90)],
        [(300, 0, 0), (300, 46, 60)],
        [(260, 0, 0), (280, 25, 0), (300, 50, 0)],
        [(300, 0, 0), (300, 50, 90), (300, -50, 90)],
        [(270, 0, 90), (320, 50, 0), (370, 0, 90), (320, -50, 0)],
    ],
    ids=["boki", "czoła", "T", "L", "skos", "schody", "H", "pierścień"],
)
def test_touching_blocks(blocks, scale):
    center = np.mean([b[:2] for b in blocks], axis=0)
    spread = [(*(center + (np.array(b[:2]) - center) * scale), b[2]) for b in blocks]
    faces, doubts = read(mat(spread, scale=scale))
    found = errors(faces, spread)
    assert not doubts and sorted(i for *_, i in found) == list(range(len(blocks)))
    assert max(mm for mm, *_ in found) < 1.5 and max(deg for _, deg, _ in found) < 2
    assert all(f.split for f in faces)


@pytest.mark.parametrize(
    ("blocks", "reason"),
    [
        # Trzy klocki obok siebie to kwadrat 75 × 75 mm. Mogą leżeć w poziomie albo w pionie.
        ([(300, 0, 0), (300, 25, 0), (300, 50, 0)], outlines.TOUCH),
        ([(300, 0, 0), (300, 0, 90)], outlines.TOUCH),
        ([(300, 0, 0), (320, 10, 30)], outlines.SHAPE),
        ([(190, 0, 0)], outlines.EDGE),
    ],
    ids=["kwadrat", "krzyż", "na sobie", "krawędź"],
)
def test_unclear_shapes_are_doubts(blocks, reason):
    faces, doubts = read(mat(blocks))
    assert not faces and [d.reason for d in doubts] == [reason]


def test_never_guesses_random_contacts():
    """W losowych stykach każde wykrycie jest prawdziwe, a brakujący klocek zawsze ma ostrzeżenie."""
    rng, right, count = np.random.default_rng(3), 0, 0
    for trial in range(40):
        blocks = [(300, 0, float(rng.uniform(0, 180)))]
        while len(blocks) < 3:
            x, y, yaw = blocks[rng.integers(len(blocks))]
            turn, way = yaw + rng.choice([0, 90, rng.uniform(0, 180)]), rng.uniform(0, 2 * math.pi)
            for far in np.arange(15, 95, 0.5):
                new = (x + far * math.cos(way), y + far * math.sin(way), float(turn % 180))
                if all(cv2.rotatedRectangleIntersection(rect(new), rect(b))[0] == 0 for b in blocks):
                    break
            points = outline(*new)
            if points.min() > 6 and (points.max(axis=0) < (474, 594)).all():
                blocks.append(new)
        faces, doubts = read(mat(blocks, seed=trial))
        found = errors(faces, blocks)
        assert all(mm < 4 and deg < 5 for mm, deg, _ in found), blocks
        assert len({i for *_, i in found}) == len(faces)
        assert len(faces) == 3 or doubts
        right, count = right + len(faces), count + 3
    assert right > 0.7 * count


def rect(block):
    x, y, yaw = block
    return (x, y), (75, 25), yaw


def test_glare_and_shadow():
    image = mat([(300, 0, 0), (300, 80, 0)])
    # Refleks na podłożu styka się z klockiem i zmienia jego obrys.
    cv2.circle(image, (330, 300), 28, (255, 255, 255), -1)
    faces, doubts = read(image)
    assert [round(f.y) for f in faces] == [80]
    assert len(doubts) == 1 and abs(doubts[0].y) < 10
    # Ciemny cień na środku klocka dzieli go na części, których program nie zgaduje.
    image = mat([(300, 0, 0), (300, 80, 0)])
    image[:, 200:290][230:] = (image[:, 200:290][230:] * 0.2).astype(np.uint8)
    faces, doubts = read(image)
    assert [round(f.y) for f in faces] == [80] and doubts


def test_low_contrast_is_not_certain():
    faces, doubts = read(mat([(300, 0, 0)], dark=100, light=(115, 115, 115), noise=0))
    assert not faces and doubts[0].reason == outlines.FAINT


def test_empty_and_small_things():
    image = mat([(300, 0, 0)])
    cv2.circle(image, (60, 60), 8, (230, 230, 230), -1)
    faces, doubts = read(image)
    assert len(faces) == 1 and not doubts and faces[0].confidence > 0.7 and not faces[0].split


def test_figures_touching_at_a_point():
    image, corners = example()
    image[:] = 225
    for x in (150, 202):
        cv2.circle(image, (x, 300), 26, (53, 65, 225), -1)
    cv2.rectangle(image, (300, 300), (350, 350), (230, 114, 39), -1)
    cv2.rectangle(image, (350, 350), (400, 400), (230, 114, 39), -1)
    items, _ = scan(image, corners, annotate=False)
    assert sorted(i.shape for i in items) == ["koło", "koło", "kwadrat", "kwadrat"]
    circles = sorted(i.x for i in items if i.shape == "koło")
    assert circles == pytest.approx([255, 281], abs=1.5)
    cv2.rectangle(image, (120, 300), (240, 360), (53, 65, 225), -1)
    with pytest.raises(ValueError):
        scan(image, corners)


@pytest.fixture
def session():
    s = VisionSession(load_config())
    yield s
    s.close()


def block(image, x, y, yaw):
    """Klocek na obrazie całej platformy."""
    points = cv2.boxPoints(((2 * (x + 80), 2 * (365 - y)), (150, 50), -yaw))
    cv2.fillConvexPoly(image, np.rint(points).astype(np.int32), (136, 196, 234))


def show(s, image):
    s.set_mode(True)
    s.raw = image
    s.map_or_corners()


def test_doubt_blocks_every_plan(session):
    image = demo_scattered()
    show(session, image)
    assert session.allowed.shape and not session.doubts
    block(image, 250, -290, 0)
    block(image, 250, -290, 60)
    show(session, image)
    assert session.tracks and session.doubts
    can = session.allowed
    assert not (can.scene or can.sort or can.shape or can.resume)
    assert "Niepewny obrys przy X 250, Y -290 mm" in text(session.info)
    for mode in ("tower", "stack", None):
        with pytest.raises(Fault) as caught:
            session.finish(mode)
        assert caught.value.code is Code.DOUBT
    show(session, demo_scattered())
    assert not session.doubts and session.allowed.shape


def test_tower_is_confirmed_by_user(session):
    """Pełna warstwa wieży jest niejednoznaczna. Przy wznowieniu jej pola podaje użytkownik."""
    image = board_demo(True)
    image[430:1030, 520:] = 27
    for shift in (-25, 0, 25):
        block(image, TOWER[0] + shift, TOWER[1], 90)
    block(image, 200, -200, 90)
    show(session, image)
    assert (len(session.tracks), len(session.doubts)) == (1, 1), (text(session.info), session.doubts)
    assert session.allowed.resume and not session.allowed.shape
    block(image, 200, -200, 0)
    block(image, 100, -230, 90)
    show(session, image)
    assert session.tracks and not session.allowed.resume

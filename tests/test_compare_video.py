"""Nagranie w teście jest rysowane przez program. Nie zastępuje próby na prototypie."""

import json

import numpy as np
import pytest

from tools import compare_video

cv2 = pytest.importorskip("cv2")

FIXED = {0: (-150, 20), 1: (150, 20), 2: (150, 220), 3: (-150, 220)}
SCALE = 2.5  # piksele na mm w rysunku płaszczyzny


def path(t):
    """Ruch modelu przez 1,5 s."""
    u = np.clip(t / 1.5, 0, 1)
    u = u * u * (3 - 2 * u)
    return np.array([-80 + 160 * u, 80 + 60 * np.sin(np.pi * u)])


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    folder = tmp_path_factory.mktemp("nagranie")
    words = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    size = 75
    images = {i: cv2.aruco.generateImageMarker(words, i, size) for i in (*FIXED, 10)}

    def pixel(p):
        return np.array([500 + p[0] * SCALE, 650 - p[1] * SCALE])

    corners = np.float32([[0, 0], [1000, 0], [1000, 700], [0, 700]])
    view = cv2.getPerspectiveTransform(corners, np.float32([[60, 40], [930, 90], [980, 690], [30, 640]]))
    writer = cv2.VideoWriter(str(folder / "ruch.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 30, (1000, 700))
    assert writer.isOpened()
    for k in range(75):
        plane = np.full((700, 1000), 235, np.uint8)
        # Prototyp rusza po 0,4 s i jest przesunięty o 3 mm w poziomie.
        places = {**FIXED, 10: path(k / 30 - 0.4) + [3, 0]}
        for i, place in places.items():
            shift = np.float32([[1, 0, 0], [0, 1, 0]])
            shift[:, 2] = pixel(place) - (size - 1) / 2
            layer = cv2.warpAffine(images[i], shift, (1000, 700), borderValue=235)
            plane = np.minimum(plane, layer)
        frame = cv2.warpPerspective(plane, view, (1000, 700), borderValue=235)
        writer.write(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
    writer.release()
    layout = dict(rozmiar_mm=30, tcp=10, odniesienie={str(k): v for k, v in FIXED.items()})
    (folder / "znaczniki.json").write_text(json.dumps(layout), encoding="utf-8")
    rows = ["t_s;x_mm;y_mm;z_mm"] + [
        f"{t:.4f};155;{path(t)[0]:.4f};{path(t)[1]:.4f}" for t in np.linspace(0, 1.5, 60)
    ]
    (folder / "ruch.csv").write_text("\n".join(rows), encoding="utf-8")
    return folder


def test_known_offset_and_delay(recording, tmp_path):
    result = compare_video.report(
        recording / "ruch.avi", recording / "ruch.csv", recording / "znaczniki.json", tmp_path
    )
    assert result["klatki"] == 75 and result["zmierzone"] >= 70
    assert result["poczatek_s"] == pytest.approx(0.4, abs=0.04)
    # Po ruchu widać całe przesunięcie. W ruchu dopasowanie czasu może pochłonąć jego część.
    assert result["koniec_mm"] == pytest.approx(3, abs=0.3) and 1.5 < result["rmse_mm"] < 3.3
    assert "| Różnica po ruchu | " in (tmp_path / "raport.md").read_text(encoding="utf-8")
    assert (
        (tmp_path / "porownanie.csv")
        .read_text(encoding="utf-8")
        .startswith("t_s;y_nagranie_mm;z_nagranie_mm")
    )


def test_offset_correction(recording, tmp_path):
    layout = json.loads((recording / "znaczniki.json").read_text(encoding="utf-8")) | {
        "przesuniecie_mm": [-3, 0]
    }
    path = tmp_path / "znaczniki.json"
    path.write_text(json.dumps(layout), encoding="utf-8")
    result = compare_video.report(recording / "ruch.avi", recording / "ruch.csv", path, tmp_path)
    assert result["maksimum_mm"] < 0.6


def test_wrong_input(recording, tmp_path):
    layout = json.loads((recording / "znaczniki.json").read_text(encoding="utf-8"))
    three = dict(list(layout["odniesienie"].items())[:3])
    line = {str(i): [i * 50, 10] for i in range(4)}
    for change in (
        dict(odniesienie=three),
        dict(odniesienie=line),
        dict(tcp=0),
        dict(rozmiar_mm=0),
        dict(odniesienie=[]),
    ):
        path = tmp_path / "zły.json"
        path.write_text(json.dumps(layout | change), encoding="utf-8")
        with pytest.raises(ValueError):
            compare_video.markers(path)
    with pytest.raises(ValueError, match="otworzyć"):
        compare_video.track(tmp_path / "brak.avi", {}, 10)
    with pytest.raises(ValueError, match="widoczne"):
        compare_video.track(recording / "ruch.avi", {i: (0, 0) for i in range(20, 24)}, 10)
    with pytest.raises(ValueError, match="kolumny"):
        compare_video.read_motion(recording / "znaczniki.json", "yz")

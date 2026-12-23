"""Zbiór zdjęć i ocena detekcji na obrazach narysowanych przez test."""

from collections import Counter
import json
import math

import cv2
import numpy as np
import pytest

from tools import detection_data as data
from tools import detection_report as tool

from .scattered import demo_scattered
from .test_outlines import mat, outline
from .vision import Profile

CORNERS = [[0, 0], [480, 0], [480, 600], [0, 600]]
LAYOUT = [(240, 80, 20), (350, 60, 100), (270, -60, 0), (270, -35, 0)]


def save(path, image):
    cv2.imencode(".png", image)[1].tofile(path)


def polygon(points, label="klocek"):
    return f'<polygon label="{label}" occluded="0" points="{";".join(f"{x:.2f},{y:.2f}" for x, y in points)}"/>'


@pytest.fixture
def dataset(tmp_path):
    """Trzy sesje po dwa zdjęcia: światło równe i refleks na jednym klocku."""
    (tmp_path / "mata.json").write_text(Profile((480, 600), CORNERS).dumps(), encoding="utf-8")
    rows, xml = [";".join(data.FIELDS)], []
    for n in range(3):
        blocks = [(x + 4 * n, y, yaw) for x, y, yaw in LAYOUT]
        for light in ("równe", "refleks"):
            image = mat(blocks, seed=n)
            if light == "refleks":
                x, y, _ = blocks[0]
                cv2.circle(image, (round(2 * (x - 180)) + 40, round(2 * (150 - y)) - 50), 30, (255, 255, 255), -1)
            name = f"s{n}_{light}.png"
            save(tmp_path / name, image)
            rows.append(f"{name};sesja{n};uklad{n};{light};klocki;mata.json")
            xml.append(f'<image name="{name}">{"".join(polygon(outline(*b)) for b in blocks)}</image>')
    (tmp_path / "zbior.csv").write_text("\n".join(rows), encoding="utf-8-sig")
    (tmp_path / "cvat.xml").write_text(f"<annotations>{''.join(xml)}</annotations>", encoding="utf-8")
    return tmp_path


def test_editors_give_the_same_outline(tmp_path):
    corners = np.array(outline(270, 40, 25), float)
    (x, y), (w, h), angle = cv2.minAreaRect(np.float32(corners))
    (tmp_path / "a.xml").write_text(
        f'<annotations><image name="dir/a.png"><box label="Klocek" occluded="1" xtl="{x - w / 2}" ytl="{y - h / 2}" '
        f'xbr="{x + w / 2}" ybr="{y + h / 2}" rotation="{angle}"/></image></annotations>',
        encoding="utf-8",
    )
    a = math.radians(angle)
    start = np.array([x, y]) + np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) @ [-w / 2, -h / 2]
    size = dict(original_width=480, original_height=600)
    value = dict(x=start[0] / 4.8, y=start[1] / 6, width=w / 4.8, height=h / 6, rotation=angle)
    items = [
        dict(type="rectanglelabels", value=dict(value, rectanglelabels=["klocek"]), **size),
        dict(type="polygonlabels", value=dict(points=(corners / [4.8, 6]).tolist(), polygonlabels=["klocek"]), **size),
    ]
    task = dict(id=1, data=dict(image="/data/upload/1/ab12cd34-a.png"), annotations=[dict(result=items)])
    (tmp_path / "a.json").write_text(json.dumps([task]), encoding="utf-8")
    photo = data.Photo(tmp_path / "a.png", "s", "", "równe", "klocki", None)
    for name in ("a.xml", "a.json"):
        found, extra = data.marks(tmp_path / name, [photo])
        assert not extra
        for m in found["a.png"]:
            assert m.label == "klocek" and tool.overlap(m.points, corners) > 0.99
    assert data.cvat(tmp_path / "a.xml")["a.png"][0].hidden


def test_check_finds_mistakes(dataset):
    photos = data.sheet(dataset / "zbior.csv")
    found, extra = data.marks(dataset / "cvat.xml", photos)
    assert data.check(photos, found, extra) == []
    found[photos[0].name].append(data.Mark("cegła", np.array([[700, 0], [800, 0], [800, 90]])))
    found[photos[1].name].append(found[photos[1].name][0])
    del found[photos[2].name]
    photos[4].path.write_bytes(photos[3].path.read_bytes())
    photos[5].path.unlink()
    text = "\n".join(data.check(photos, found, ["obce.png"]))
    for part in ("nieznana etykieta", "poza zdjęciem", "pokrywa się", "brak oznaczeń", "kopia zdjęcia", "brak pliku", "brak w arkuszu"):
        assert part in text
    (dataset / "zly.xml").write_text('<!DOCTYPE a [<!ENTITY b "c">]><a/>', encoding="utf-8")
    with pytest.raises(ValueError, match="definicje"):
        data.cvat(dataset / "zly.xml")


def test_split_keeps_sessions_together(dataset):
    photos = data.sheet(dataset / "zbior.csv")
    first = data.split(photos, 0.3, 1)
    assert Counter(first["sesje"].values()) == {"test": 1, "strojenie": 2}
    assert first == data.split(photos, 0.3, 1)
    test, tune = (data.chosen(photos, first, name) for name in ("test", "strojenie"))
    assert len(test) == 2 and not {p.session for p in test} & {p.session for p in tune}
    # Nowa sesja nie przenosi zdjęć między zbiorami.
    path = dataset / "nowe.png"
    save(path, mat(LAYOUT, seed=99))
    more = [*photos, data.Photo(path, "sesja9", "", "równe", "klocki", None)]
    second = data.split(more, 0.3, 7, first)
    assert first["sesje"].items() <= second["sesje"].items()
    save(test[0].path, mat(LAYOUT, seed=98))
    with pytest.raises(ValueError, match="zmieniono"):
        data.chosen(photos, first, "test")
    with pytest.raises(ValueError, match="2 sesji"):
        data.split(photos[:2])
    tune[0].path.write_bytes(test[1].path.read_bytes())
    with pytest.raises(ValueError, match="obu zbiorach"):
        data.split(photos, 0.3, 1)


def test_report_from_command_line(dataset, capsys):
    paths = [str(dataset / n) for n in ("zbior.csv", "cvat.xml", "podzial.json")]
    assert data.main(["check", *paths[:2]]) == 0
    assert data.main(["split", paths[0], paths[2], "--test", "0.6", "--seed", "2"]) == 0
    assert tool.main(["photos", *paths, str(dataset / "raport")]) == 0
    result = json.loads((dataset / "raport" / "wynik.json").read_text(encoding="utf-8"))
    r = result["wynik"]
    n = r["zdjecia"] // 2
    # W świetle refleksu jeden klocek z czterech jest niepewny, ale nie znika bez ostrzeżenia.
    assert (r["klocki"], r["trafione"], r["falszywe"]) == (8 * n, 7 * n, 0)
    assert (r["odrzucone"], r["pominiete"]) == (n, 0)
    assert r["precision"] == 1 and r["recall"] == pytest.approx(7 / 8) and r["f1"] == pytest.approx(14 / 15)
    assert r["blad_mm_p95"] < 1 and r["blad_stopnie_p95"] < 1
    change = result["swiatlo"]["refleks"]["roznica"]
    assert change["sceny"] == n and change["f1"] == pytest.approx(6 / 7 - 1)
    assert "| refleks |" in (dataset / "raport" / "raport.md").read_text(encoding="utf-8")
    assert (dataset / "raport" / "progi.csv").read_text(encoding="utf-8").count("\n") == 11


def test_wrong_and_missed_blocks_are_counted():
    photo = data.Photo(None, "s", "", "równe", "klocki", None)
    base = dict(photo=photo, rejected=0, shift=[], turn=[], bright=0.0)
    rows = [
        dict(base, truth=4, hits=3, false=1, silent=1, hit_confidence=[0.9, 0.8, 0.3], false_confidence=[0.2]),
        dict(base, truth=0, hits=0, false=0, silent=0, hit_confidence=[], false_confidence=[]),
    ]
    t = tool.total(rows)
    assert (t["precision"], t["recall"], t["f1"], t["pominiete"]) == (0.75, 0.75, 0.75, 1)
    table = {row[0]: row[1:] for row in tool.levels(rows)}
    assert table[0.3][:4] == (3, 0, 1.0, 0.75) and table[0.5][:2] == (2, 0)
    assert tool.total(rows[1:])["f1"] is None


def test_whole_platform_and_lens():
    """Bez profilu mapę wyznaczają kolorowe znaczniki."""
    image = demo_scattered()
    corrected, corners, wide, to_mm = tool.mapping(Profile(image.shape[1::-1], []), image)
    assert wide and to_mm([[2 * (110 + 80), 2 * (365 + 200)]])[0] == pytest.approx([110, -200], abs=0.5)
    found, doubts, _ = tool.detect(corrected, corners, wide, "klocki")
    assert len(found) == 9 and not doubts


def film(paths, hidden, covered=()):
    """Klatki i prawda dla klocków jadących po prostych torach. hidden: klatki, w których znika obraz."""
    frames, truth = [], {}
    for n in range(24):
        blocks = {key: (x + vx * n, y + vy * n, 90.0) for key, (x, y, vx, vy) in paths.items()}
        shown = [b for key, b in blocks.items() if not (n in hidden and key in covered)]
        frames.append(mat(shown, seed=n))
        truth[n] = {k: data.Mark("klocek", np.array(outline(*b)), n in hidden and k in covered) for k, b in blocks.items()}
    return frames, truth


@pytest.mark.parametrize(("gap", "same"), [(3, True), (8, False)])
def test_tracking_after_occlusion(gap, same):
    frames, truth = film({0: (220, 60, 4, 0), 1: (220, -60, 4, 0)}, range(8, 8 + gap), {0})
    rows = tool.follow(frames, truth, Profile((480, 600), CORNERS))
    s = tool.follow_summary(rows)
    assert (s["pomylony"], s["niewykryty"], s["powroty"]) == (0, 0, 1)
    assert (s["powroty_zgodne"], s["nowy numer"]) == ((1, 0) if same else (0, 1))


def test_taken_number_is_counted():
    """Klocek zabrany w przerwie, a w jego miejscu inny. Numer przechodzi na niego i raport to pokazuje."""
    frames, truth = film({0: (250, 0, 0, 0)}, range(8, 10), {0})
    for n in range(10, 24):
        truth[n] = {5: truth[n][0]}
    s = tool.follow_summary(tool.follow(frames, truth, Profile((480, 600), CORNERS)))
    assert s["pomylony"] == 1


def test_video_file(tmp_path, capsys):
    frames, truth = film({0: (220, 60, 4, 0), 1: (220, -60, 4, 0)}, range(8, 11), {0})
    video = cv2.VideoWriter(str(tmp_path / "f.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 15, (480, 600))
    for image in frames:
        video.write(image)
    video.release()
    tracks = []
    for key in (0, 1):
        nodes = [polygon(t[key].points).replace("<polygon", f'<polygon outside="0" frame="{n}"') for n, t in truth.items()]
        tracks.append(f'<track id="{key}" label="klocek">{"".join(nodes)}</track>')
    (tmp_path / "tory.xml").write_text(f"<annotations>{''.join(tracks)}</annotations>", encoding="utf-8")
    (tmp_path / "mata.json").write_text(Profile((480, 600), CORNERS).dumps(), encoding="utf-8")
    args = ["video", str(tmp_path / "f.avi"), str(tmp_path / "tory.xml"), str(tmp_path / "raport")]
    assert tool.main([*args, "--profile", str(tmp_path / "mata.json")]) == 0
    assert "Pomylone numery: 0, nowe numery: 0" in capsys.readouterr().out
    assert (tmp_path / "raport" / "sledzenie.csv").read_text(encoding="utf-8").count("\n") == 49

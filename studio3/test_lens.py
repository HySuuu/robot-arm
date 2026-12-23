"""Zdjęcia w testach rysuje program. Nie zastępują prób z prawdziwą kamerą."""

from datetime import datetime, timezone
import json
import math
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from host.config import load_config
from host.vision import device
from host.vision.device import Device
from tools import calibrate_camera as tool

from .codes import Code
from .fakes import still
from .faults import Fault
from .lens import (
    GRID,
    Board,
    Plane,
    Result,
    View,
    coverage,
    error_map,
    estimate,
    heatmap,
    missing,
    project,
    solve,
    tilt,
)
from .messages import text
from .session import VisionSession
from .vision import Profile, demo

SIZE = 640, 480
MATRIX = np.array([[600.0, 0, 322], [0, 598, 243], [0, 0, 1]])
LENS = np.array([-0.12, 0.05, 0.001, -0.0008, 0.0])
BOARD = Board()


def draw(texture, scale, origin, rotation, shift, value=200):
    """Zdjęcie płaskiej tekstury. scale w pikselach na mm, origin to piksel punktu (0, 0) mm."""
    grid = np.stack(np.meshgrid(np.arange(SIZE[0]), np.arange(SIZE[1])), -1).reshape(-1, 1, 2).astype(float)
    plane = Plane(np.asarray(rotation, float), np.asarray(shift, float), np.zeros((4, 3)), MATRIX, LENS)
    where = plane.locate(grid) * scale + origin
    u, v = where.astype(np.float32).T.reshape(2, SIZE[1], SIZE[0])
    # Rozmycie zapobiega schodkom przy zmniejszaniu tekstury.
    soft = cv2.GaussianBlur(texture, (0, 0), 1.6)
    return cv2.remap(soft, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=value)


def board_photo(rotation, shift):
    texture = cv2.copyMakeBorder(BOARD.image(dpi=130), 80, 80, 80, 80, cv2.BORDER_CONSTANT, value=255)
    gray = draw(texture, 130 / 25.4, (80, 80), rotation, shift)
    noise = np.random.default_rng(3).normal(0, 1.5, gray.shape)
    return cv2.cvtColor(np.clip(gray + noise, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def pose(i):
    """Plansza 250 × 175 mm w różnych częściach kadru."""
    rotation = np.array([0.45 * math.sin(2 * i), 0.45 * math.cos(1.3 * i), 0.15 * math.sin(i)])
    place = np.array([[-70, -55], [70, -55], [70, 55], [-70, 55], [0, 0]][i % 5], float)
    center = cv2.Rodrigues(rotation)[0] @ [125, 87.5, 0]
    return rotation, np.array([*place, 330 + 12 * (i % 4)]) - center


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    path = tmp_path_factory.mktemp("zdjecia")
    for i in range(15):
        cv2.imencode(".png", board_photo(*pose(i)))[1].tofile(path / f"ujecie{i:02}.png")
    return path


@pytest.fixture(scope="module")
def session(folder, tmp_path_factory):
    when = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    return tool.archive(folder, tmp_path_factory.mktemp("archiwum"), device=Device("usb:1:2", "Testowa"), now=when)


def test_recovers_lens(session):
    _, r = session
    assert len(r.views) == 15 and r.rms < 0.3
    assert r.matrix == pytest.approx(MATRIX, abs=4) and r.distortion.ravel()[0] == pytest.approx(-0.12, abs=0.02)
    # Znane błędy mieszczą się w kilku odchyleniach podanych przez kalibrację.
    truth = [600, 598, 322, 243]
    found = r.matrix[[0, 1, 0, 1], [0, 1, 2, 2]]
    assert (np.abs(found - truth) < 5 * np.sqrt(np.diag(r.covariance))[:4] + 0.5).all()


def test_coverage_names_missing_places():
    views = [View("a", np.arange(4), np.array([[10, 10], [100, 20], [30, 200], [630, 470]], float))]
    counts = coverage(views, SIZE)
    assert counts.shape == GRID[::-1] and counts.sum() == 4 and counts[0, 0] == 1 and counts[5, 7] == 1
    half = np.ones(GRID[::-1], int)
    half[:, 5:] = 0
    assert missing(half) == ["górny prawy", "środek prawy", "dolny prawy"]
    middle = np.ones(GRID[::-1], int)
    middle[2:4, 3:6] = 0
    assert missing(middle) == ["środek"]


def test_warnings_for_poor_set(session):
    _, good = session
    assert good.covered >= 0.8 and not good.warnings
    left = [v for v in good.views if v.xy[:, 0].mean() < 300]
    poor = Result(SIZE, good.matrix, good.distortion, 0.2, left[:1] * 6, good.covariance, 0.1)
    assert "prawy" in poor.warnings[0] and "Pochylenia" in poor.warnings[1]
    assert tilt(View("x", None, None, np.array([math.radians(30), 0, 0]))) == pytest.approx(30)


def test_error_map_finds_local_error(session):
    _, r = session
    # Pole w kolumnie 6 i wierszu 1: x 480–560, y 80–160 px.
    inside = [((v.xy >= (480, 80)) & (v.xy < (560, 160))).all(1)[:, None] for v in r.views]
    bad = [View(v.name, v.ids, v.xy, v.rotation, v.shift, np.where(i, 2.0, 0.0) * np.ones(2)) for v, i in zip(r.views, inside)]
    rms, shift = error_map(bad, SIZE)
    row, column = np.unravel_index(np.nanargmax(rms), rms.shape)
    assert (row, column) == (1, 6) and rms[row, column] == pytest.approx(2 * math.sqrt(2)) and shift[row, column] == pytest.approx([2, 2])
    assert np.nanmin(rms) == 0 and heatmap(rms, shift, SIZE).shape == (766, 960, 3)
    empty, _ = error_map(r.views[:1], SIZE)
    assert np.isnan(empty).any()


def test_uncertainty_matches_simulation():
    rng = np.random.default_rng(0)
    world, sigma = BOARD.points, 0.3
    exact = [project(world, *pose(i), MATRIX, LENS)[0] for i in range(10)]
    ids = np.arange(len(world))
    mat = np.array([[x, y, 0.0] for x in (0, 120, 240) for y in (0, 100, 200)])
    where = np.array([0.15, -0.1, 0.05]), np.array([-120.0, -100, 420])
    corners, target = project(mat, *where, MATRIX, LENS)[0], np.array([[200.0, 150.0, 30.0]])
    pixel = project(target, *where, MATRIX, LENS)[0]
    places, predicted = [], []
    for _ in range(80):
        views = [View(str(i), ids, xy + rng.normal(0, sigma, xy.shape)) for i, xy in enumerate(exact)]
        r = estimate(views, SIZE)
        plane = Plane.fit(mat, corners + rng.normal(0, sigma, corners.shape), r.matrix, r.distortion)
        places.append(plane.locate(pixel + rng.normal(0, sigma, 2), 30)[0])
        predicted.append(plane.uncertainty([[200, 150]], r.sigma, r.covariance, 30)[0])
    places = np.array(places)
    assert np.mean(places, 0) == pytest.approx([200, 150], abs=0.15)
    assert math.sqrt(max(np.linalg.eigvalsh(np.cov(places.T)))) == pytest.approx(np.mean(predicted), rel=0.25)


def test_rejects_bad_sets(folder):
    images = [(p.name, tool.image_file(p)) for p in tool.photos(folder)]
    with pytest.raises(Fault) as few:
        solve([images[0]] * 8)
    assert few.value.code is Code.LENS_FEW_CHARUCO and "Rozpoznano 1" in str(few.value)
    with pytest.raises(Fault) as sizes:
        solve([images[0], ("mały", images[1][1][:400])])
    assert sizes.value.code is Code.LENS_PHOTO_SIZES
    r = solve([*images[:7], images[2], ("puste", np.full((480, 640, 3), 90, np.uint8))])
    assert [reason for _, reason in r.skipped] == ["powtórzone ujęcie", "widocznych 0 narożników"]
    with pytest.raises(ValueError):
        Board(square_mm=20, marker_mm=20)


def test_archive_replay(session, folder, tmp_path, capsys):
    place, r = session
    assert place.name.startswith("kalibracja-20260102-030405-")
    assert tool.replay(place) == [] and (place / "mapa.png").stat().st_size > 5000
    report = (place / "raport.md").read_text(encoding="utf-8")
    assert "usb:1:2" in report and "640×480" in report
    copy = tmp_path / "kopia"
    tool.shutil.copytree(place, copy)
    data = json.loads((copy / "profil.json").read_text(encoding="utf-8"))
    data["matrix"][0][0] += 1
    (copy / "profil.json").write_text(json.dumps(data), encoding="utf-8")
    assert tool.replay(copy) == ["profil.json nie pochodzi z tej sesji"]
    (copy / "zdjecia" / "ujecie03.png").unlink()
    assert tool.replay(copy) == ["zdjęcia różnią się od zapisanych"]
    assert tool.main(["replay", str(copy)]) == 1 and "Różnice" in capsys.readouterr().out


def test_independent_validation(session, folder, tmp_path):
    place, _ = session
    for i in (20, 23):
        cv2.imencode(".png", board_photo(*pose(i)))[1].tofile(tmp_path / f"nowe{i}.png")
    checks = tool.check(place, tmp_path)
    assert len(checks) == 2 and all(c.control >= 12 and c.rms_px < 0.4 and c.rms_mm < 0.3 for c in checks)
    # Bez korekcji dystorsji ten sam zestaw daje wyraźnie większy błąd.
    raw = Profile(SIZE, [], MATRIX.tolist(), [0, 0, 0, 0, 0])
    plain = tool.validate(((p.name, tool.image_file(p)) for p in tool.photos(tmp_path)), raw)
    assert min(c.rms_px for c in plain) > 2 * max(c.rms_px for c in checks)
    with pytest.raises(ValueError, match="niezależnie"):
        tool.check(place, folder)


def test_three_heights(session, tmp_path):
    place, r = session
    # Kamera nad matą, oś Z w górę, lekko pochylona.
    turn = cv2.Rodrigues(np.array([0.12, 0.05, 0.0]))[0] @ np.diag([1.0, -1, -1])
    rotation = cv2.Rodrigues(turn)[0].ravel()
    shift = np.array([0, 0, 480.0]) - turn @ [300, 0, 0]
    flat = r.profile()
    corners = project(np.column_stack([tool.MAT, np.zeros(4)]), rotation, shift, r.matrix, np.zeros(5))[0]
    rows = ["zdjecie;wysokosc_mm;x_mm;y_mm;uwagi"]
    for height in (15, 30, 45):
        texture = np.full((1200, 1200), 40, np.uint8)  # 3 px/mm, środek (300, 0) w (600, 600)
        block = cv2.boxPoints(((600 + 3 * 50, 600 + 3 * 60), (75 * 3, 25 * 3), 20))
        cv2.fillConvexPoly(texture, np.rint(block * 16).astype(int), 235, cv2.LINE_AA, 4)
        lifted = shift + turn @ [0, 0, height]
        # draw() liczy z Y w górę, dlatego tekstura jest odbita.
        photo = draw(texture[::-1].copy(), 3, (600 - 900, 600), rotation, lifted, 40)
        cv2.imencode(".png", cv2.cvtColor(photo, cv2.COLOR_GRAY2BGR))[1].tofile(tmp_path / f"h{height}.png")
        rows.append(f"h{height}.png;{height};350;-60;")
    sheet = tmp_path / "pomiar.csv"
    sheet.write_text("\n".join(rows), encoding="utf-8-sig")
    found = tool.heights(place, sheet, corners)
    assert [h for _, h, *_ in found] == [15, 30, 45] and all(fixed < 0.8 for *_, fixed, _ in found)
    plain = [p for *_, p in found]
    # Bez poprawki błąd rośnie, a wyższy klocek wygląda na zbyt duży i nie zostaje rozpoznany.
    assert plain[0] > 1.5 and plain[2] is None
    assert flat.matrix == r.matrix.tolist()
    sheet.write_text("\n".join([rows[0], "h15.png;15;210;90;"]), encoding="utf-8")
    with pytest.raises(ValueError, match="Nie znaleziono"):
        tool.heights(place, sheet, corners)


def test_precision_table(session, tmp_path, capsys):
    place, _ = session
    corners = [[150, 60], [490, 60], [490, 470], [150, 470]]
    rows = tool.precision(place, corners, 15, 1.0)
    by_place = {(x, y): mm for x, y, mm in rows}
    # Około 1,4 px na mm i błąd kliknięcia 1 px dają błąd rzędu 1 mm.
    assert len(rows) == 9 and all(0.7 < mm < 3 for mm in by_place.values())
    exact = tool.precision(place, corners, 15, 0.0)
    assert max(mm for *_, mm in exact) < 0.2
    mat = tmp_path / "mata.json"
    mat.write_text(json.dumps(dict(corners=corners)), encoding="utf-8")
    assert tool.main(["precision", str(place), "--mat", str(mat)]) == 0
    assert "Największa niepewność" in capsys.readouterr().out


def test_empty_sheet_is_rejected():
    with pytest.raises(ValueError, match="wypełnionych"):
        tool.read_heights("docs/pomiar_wysokosci.csv")


def test_profile_blocks_other_size_and_camera(session, tmp_path):
    place, r = session
    frame, corners = demo()
    size = frame.shape[1::-1]
    with pytest.raises(Fault) as wrong:
        r.profile().validate((1280, 960))  # te same proporcje też wymagają osobnej kalibracji
    assert wrong.value.code is Code.LENS_SIZE and "640×480" in str(wrong.value) and "1280×960" in str(wrong.value)
    path = tmp_path / "profil.json"
    own = Profile(size, np.asarray(corners).tolist(), camera_id="usb:1:2", camera_name="Testowa")
    path.write_text(own.dumps(), encoding="utf-8")
    seen = {0: Device("usb:9:9", "Inna")}
    s = VisionSession(load_config(), open_source=lambda *_: None, identify_device=seen.get)
    s.raw, s.camera = frame, still(frame)
    with pytest.raises(Fault) as other:
        s.load_profile(path)
    assert other.value.code is Code.LENS_CAMERA and "Testowa" in str(other.value) and s.profile is None
    seen[0] = Device()
    s.load_profile(path)
    assert s.profile.camera_id == own.camera_id and s.monitor.code is Code.LENS_CAMERA_UNKNOWN and "Testowa" in text(s.monitor)
    seen[0] = Device("usb:1:2")
    s.load_profile(path)
    assert s.monitor is None
    # Starszy profil bez identyfikatora działa jak dotąd.
    old = {k: v for k, v in json.loads(own.dumps()).items() if not k.startswith("camera")}
    path.write_text(json.dumps(old), encoding="utf-8")
    seen[0] = Device("usb:9:9")
    s.load_profile(path)
    assert s.profile.camera_id == "" and "camera_id" not in s.profile.dumps()


def test_studio_accepts_charuco_photos(folder, session):
    from .profiles import LensProfiles

    profile, rms = LensProfiles().calibrate([str(p) for p in tool.photos(folder)])
    assert rms == pytest.approx(session[1].rms) and np.allclose(profile.matrix, session[1].matrix)


def test_printed_board(tmp_path, capsys):
    out = tmp_path / "plansza.png"
    tool.main(["board", str(out)])
    raw = out.read_bytes()
    at = raw.index(b"pHYs")
    assert int.from_bytes(raw[at + 4 : at + 8], "big") == 11811  # 300 dpi
    image = tool.image_file(out)
    assert image.shape[:2] == (7 * 295, 10 * 295) and len(BOARD.find(image)[0]) == 54


def test_device_identity(tmp_path, monkeypatch):
    usb = tmp_path / "usb1"
    (usb / "iface").mkdir(parents=True)
    for name, value in dict(idVendor="046d", idProduct="0825", serial="A1").items():
        (usb / name).write_text(value + "\n")
    node = tmp_path / "v4l" / "video2"
    node.mkdir(parents=True)
    (node / "name").write_text("Kamera\n")
    try:
        (node / "device").symlink_to(usb / "iface")
    except OSError:
        pass  # Windows bez uprawnień do dowiązań symbolicznych
    else:
        assert device.linux(2, tmp_path / "v4l") == Device("usb:046d:0825:A1", "Kamera")
        assert device.linux(5, tmp_path / "v4l") == Device()
    one = '{"DeviceID":"USB\\\\VID_1","Name":"Kamera ą"}'
    assert device.windows(one) == Device("USB\\VID_1", "Kamera ą")
    assert device.windows(f"[{one},{one}]") == Device() == device.windows("")
    monkeypatch.setattr(device, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(device.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert device.identify(0) == Device()

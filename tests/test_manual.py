"""Rysunki montażu, wydruki i długości przewodów z dokumentacji."""

import re

import numpy as np
import pytest

from host.config import load_config
from host.config.tools import ADAPTIVE
from host.simulation.assembly import SEAT_MM, STL, assembly, mesh
from tools import check_prints, wire_lengths
from tools.check_documents import ROOT
from tools.drawing import fit, shaded, view


def cylinder(name, x, y, radius):
    """Środek otworu w układzie pliku STL, liczony z punktów na jego ściance."""
    points = mesh(name).reshape(-1, 3).astype(float)
    ring = points[np.abs(np.hypot(points[:, 0] - x, points[:, 1] - y) - radius) < 0.05]
    assert len(ring) > 20
    return (ring.min(0) + ring.max(0)) / 2


@pytest.mark.parametrize("tool", ["jenga", "adaptacyjny"])
def test_quick_release_holes_are_coaxial(tool):
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg, None if tool == "jenga" else 5)
    grip = parts.frames[2]
    spots = {"gniazdo_nadgarstka": (51, 22, 1.75), "pokretlo_blokady": (0, 0, 1.8)}
    spots["adapter_Jenga" if tool == "jenga" else "korpus_adaptacyjny"] = (
        (7.5, 21, 1.8) if tool == "jenga" else (30, 0, 1.8)
    )
    centers = []
    for name, (x, y, r) in spots.items():
        _, mat, xyz = parts.poses[name]
        centers.append((xyz + mat @ cylinder(name, x, y, r)) @ grip)
    # Otwory ucha gniazda, adaptera i pokrętła leżą na jednej prostej równoległej do chwytaka.
    assert np.ptp(centers, axis=0)[1:] == pytest.approx([0, 0], abs=0.05)


def test_adapter_rests_on_socket():
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg)
    wrist, _ = parts.frames[1][2]
    axis = parts.frames[2][:, 0]
    along = {n: (parts[n].reshape(-1, 3) - wrist) @ axis for n in ("gniazdo_nadgarstka", "adapter_Jenga")}
    # Dno rowka gniazda leży 6,5 mm od jego spodu, a jaskółczy ogon nie może w nie wejść.
    floor = along["gniazdo_nadgarstka"].min() + 6.5
    assert along["adapter_Jenga"].min() == pytest.approx(SEAT_MM, abs=0.01)
    assert 0 < along["adapter_Jenga"].min() - floor < 0.2


def test_adaptive_tcp_matches_geometry():
    cfg = load_config()
    _, tip, _ = assembly(cfg.rest_angles, cfg, 0)
    parts, _, _ = assembly(cfg.rest_angles, cfg, 0)
    offset = (tip - parts.frames[1][2][0]) @ parts.frames[2]
    assert offset == pytest.approx(ADAPTIVE.offset, abs=0.01)


def test_stl_files_are_printable():
    rows = {name: rest for name, *rest in check_prints.report((220, 220))}
    assert len(rows) == len(list(STL.glob("*.stl"))) == 26
    assert all(solid and angle is not None for _, solid, angle, _ in rows.values())
    assert rows["ramie"][2] > 0 and check_prints.fits(mesh("ramie"), (200, 200)) is None
    text = (ROOT / "docs/03_druk.md").read_text(encoding="utf-8")
    assert f"obróć o {rows['ramie'][2]}°" in text and f"obróć o {rows['przedramie'][2]}°" in text


def test_open_mesh_is_found():
    triangles = mesh("czop").astype(float)
    assert check_prints.closed(triangles) and not check_prints.closed(triangles[1:])


def test_wire_table_matches_model():
    low, high = wire_lengths.limits(load_config(), steps=4)
    text = (ROOT / "docs/05_elektronika.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d) \| .*? \| .*? \| (?:(\d+)–)?(\d+) cm \| (\d+) cm \|$", text, re.M)
    assert len(rows) == 6
    for channel, first, last, total in rows:
        i = int(channel)
        assert float(last) == pytest.approx(high[i] / 10, abs=1)
        assert float(first or last) == pytest.approx(low[i] / 10, abs=1)
        assert int(total) * 10 >= high[i] + wire_lengths.BOX_MM


def test_drawing_hides_far_parts():
    square = np.array([[[0, 0, 0], [10, 0, 0], [10, 10, 0]], [[0, 0, 0], [10, 10, 0], [0, 10, 0]]], float)
    axes = view(-90, 89.9)
    scale, origin = fit(square, axes, (10, 10, 80, 80))
    picture = shaded(
        [(square, (0, 0, 200)), (square + [0, 0, 5], (0, 200, 0))], axes, scale, origin, (100, 100)
    )
    b, g, r = picture[50, 50]
    assert g > 100 and r < 30 and tuple(picture[2, 2]) == (255, 255, 255)


def test_every_step_has_a_picture():
    from tools.assembly_pictures import steps

    text = (ROOT / "docs/04_montaz.md").read_text(encoding="utf-8")
    drawn = [step.name for step in steps(load_config())]
    assert re.findall(r"img/(r2_\w+)\.png", text) == drawn
    assert all((ROOT / f"docs/img/{name}.png").is_file() for name in drawn)


def firmware(name):
    return (ROOT / "firmware/arm_controller" / name).read_text(encoding="utf-8")


def test_connection_table_matches_firmware():
    text = (ROOT / "docs/05_elektronika.md").read_text(encoding="utf-8")
    header = firmware("config.h")
    value = {n: v for n, v in re.findall(r"(\w+) = ([\w.]+);", header)}
    assert f"Uno D{value['MOTORINO_OE_PIN']} | Motorino OE" in text
    assert f"pod adresem {value['PCA9685_ADDR']}" in text
    assert f"FSR → A{value['FSR_ANALOG_CH']}" in text
    assert f"dane {value['SERIAL_BAUDRATE'].rstrip('UL')} 8N1" in text
    low, high = (set(re.search(rf"PULSE_{n}_US.*?{{(.*?)}}", header)[1].split(", ")) for n in ("MIN", "MAX"))
    assert len(low) == len(high) == 1 and f"impulsy {low.pop()}–{high.pop()} µs" in text


def test_every_firmware_error_is_described():
    codes = set(re.findall(r"ERR (\w+)", firmware("arm_logic.h") + firmware("arm_controller.ino")))
    described = set(
        re.findall(r"`ERR (\w+)`", (ROOT / "docs/82_bezpieczenstwo.md").read_text(encoding="utf-8"))
    )
    assert codes and codes <= described


def test_pdf_was_built_from_current_chapters():
    from tools import manual

    # Tytuł PDF jest zapisany jako UTF-16, skrót pozwala wykryć nieaktualny plik.
    data = manual.OUTPUT.read_bytes()
    mark = manual.source_hash()
    assert mark.encode("utf-16-be").hex().upper().encode() in data.upper() or mark.encode("utf-16-be") in data


def test_manual_links_stay_inside_document():
    from tools import manual

    for name in manual.CHAPTERS:
        for mark, _, target in manual.LINK.findall(manual.rewrite(manual.text(name))):
            assert target.startswith(("file:" if mark else ("http", "#r")))


def test_open_measurements_cover_every_waiting_stage():
    def stages(text):
        found = re.findall(r"\b(\d{3})(?:–(\d{3}))?\b", text)
        return {n for a, b in found for n in range(int(a), int(b or a) + 1)}

    report = (ROOT / "docs/77_raport_koncowy.md").read_text(encoding="utf-8")
    table = (ROOT / "docs/84_otwarte_pomiary.md").read_text(encoding="utf-8")
    waiting = [
        row.split("|")
        for row in report.splitlines()
        if re.match(r"\| (Gotowe w .*próbę|Czekają|Zablok)", row)
    ]
    assert len(waiting) == 3
    assert all(len(stages(row[3])) == int(row[2]) for row in waiting)
    rows = [row.split("|")[5] for row in table.splitlines() if row.count("|") == 6]
    assert set().union(*(stages(row[3]) for row in waiting)) == set().union(*map(stages, rows))

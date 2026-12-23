import hashlib
from pathlib import Path
import sys
import zipfile

from host.config import load_config
from host.runtime.live import resolve_model_path
from host.simulation.assembly import assembly
from host.simulation.show import motion_duration
from tools.audit_r2 import audit
from tools.build_windows import package, resources


def test_audit():
    assert not list(audit())


def test_motion_duration():
    assert motion_duration([[60], [1.25], [2.5]]) == 3.75


def test_jenga_parts():
    cfg = load_config()
    parts, _, _ = assembly(cfg.rest_angles, cfg)
    assert len(parts) == 20
    assert {
        "gniazdo_nadgarstka",
        "adapter_Jenga",
        "wspornik_A",
        "wspornik_B",
        "pokretlo_blokady",
    } <= parts.keys()


def test_installed_model(monkeypatch, tmp_path):
    folder = tmp_path / "Próba Studio"
    relative = Path("models/hand_landmarker.task")
    model = folder / relative
    model.parent.mkdir(parents=True)
    model.touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(folder / "RobotArm.exe"))
    monkeypatch.chdir(tmp_path)
    assert resolve_model_path(relative) == model.resolve()


def test_package_resources_and_digest(tmp_path):
    folder = tmp_path / "RobotArm"
    folder.mkdir()
    resources(folder)
    archive = package(folder, tmp_path)
    assert (
        archive.with_suffix(".sha256").read_text().strip() == hashlib.sha256(archive.read_bytes()).hexdigest()
    )
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert b"--festival" in z.read("RobotArm/TFNIS.cmd")
        for item in ["INSTRUKCJA.md", "models/README.md", "docs/21_cel_xyz.md", "docs/kompletacja.csv"]:
            assert z.read("RobotArm/" + item)

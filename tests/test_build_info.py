"""Dane wydania i kontrole, które zatrzymują budowę pakietu."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from host.build_info import BuildInfo, from_git, read, stamp
from tools import build_studio3, release_gate

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        who = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(
            ["git", "-C", str(tmp_path), *who, *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    (tmp_path / "a.txt").write_text("1")
    git("add", ".")
    git("commit", "-qm", "test")
    return tmp_path, git("rev-parse", "HEAD")


def test_commit_and_local_changes(repo):
    root, sha = repo
    info = from_git(root)
    assert info.commit == sha and not info.dirty and info.short == sha[:8]
    (root / "a.txt").write_text("2")
    assert from_git(root).dirty and from_git(root).short == sha[:8] + "+"
    text = "\n".join(from_git(root).lines("1.0"))
    assert sha in text and "zmiany" in text and "ze źródeł" in text


def test_copy_without_repository(repo):
    # Katalog wewnątrz obcego repozytorium nie może podać jego commita.
    inside = repo[0] / "kopia"
    inside.mkdir()
    info = from_git(inside)
    assert info.commit == "" and info.short == "bez commita" and "nieznany" in "\n".join(info.lines("1"))


def test_missing_git(monkeypatch, repo):
    monkeypatch.setenv("PATH", "")
    assert from_git(repo[0]).commit in ("", repo[1])


def test_stamp_round_trip(repo, tmp_path):
    path = tmp_path / "build.json"
    info = stamp(path, repo[0])
    assert read(path) == info and info.commit == repo[1] and info.built.endswith("UTC")


@pytest.mark.parametrize(
    "bad", ["", "[]", "{", '{"commit": 1}', '{"commit": "abc"}', '{"nowe": 1}', '{"dirty": "tak"}']
)
def test_damaged_stamp_does_not_block_start(tmp_path, bad):
    path = tmp_path / "build.json"
    path.write_text(bad)
    assert read(path) == BuildInfo()


def copy(tmp_path):
    for name in ("docs", "host", "firmware", "tools", "hardware", "tests", "studio3", "models"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    for path in ROOT.iterdir():
        if path.is_file():
            shutil.copy(path, tmp_path)
    return tmp_path


def test_release_stops_on_wrong_parts_list(tmp_path):
    root = copy(tmp_path)
    assert release_gate.problems(root) == []
    bom = root / "docs/02_bom.md"
    text = bom.read_text(encoding="utf-8")
    bom.write_text(text.replace("199,80 zł", "199,90 zł", 1), encoding="utf-8")
    assert text != bom.read_text(encoding="utf-8")
    assert any("02_bom.md" in p for p in release_gate.problems(root))
    bom.write_text(text, encoding="utf-8")
    header = root / "firmware/arm_controller/config.h"
    header.write_text(header.read_text(encoding="utf-8").replace("1", "2", 1), encoding="utf-8")
    assert any("--check" in p for p in release_gate.problems(root))
    (root / "docs/Botland_R7.xlsx").unlink()
    with pytest.raises(SystemExit, match="Wydanie zatrzymane"):
        release_gate.require(root)


def test_build_does_not_reach_pyinstaller(monkeypatch):
    monkeypatch.setattr(release_gate, "check", lambda root: iter(["docs/02_bom.md • niezgodność"]))
    monkeypatch.setattr(
        build_studio3.subprocess,
        "run",
        lambda cmd, **kw: (
            pytest.fail("PyInstaller")
            if "PyInstaller" in cmd
            else subprocess.CompletedProcess(cmd, 0, "", "")
        ),
    )
    with pytest.raises(SystemExit, match="02_bom"):
        build_studio3.main()


def test_bare_environment_hides_python():
    env = build_studio3.bare(
        {
            "PATH": "C:\\Python312",
            "PYTHONPATH": "x",
            "SystemRoot": "C:\\Windows",
            "TEMP": "t",
            "VIRTUAL_ENV": "v",
        }
    )
    assert env == {"SystemRoot": "C:\\Windows", "TEMP": "t", "PATH": "C:\\Windows\\System32;C:\\Windows"}
    assert json.dumps(env)

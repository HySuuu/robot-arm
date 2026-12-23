"""Tworzy i testuje dystrybucję Studio R2 na Windows x64."""

import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from host.build_info import stamp
from tools.release_gate import require

ROOT = Path(__file__).resolve().parents[1]
NAME = "RobotArm-Windows"


def resources(folder):
    shutil.copytree(ROOT / "docs", folder / "docs", dirs_exist_ok=True)
    for src, dst in [("23_windows", "INSTRUKCJA"), ("13_studio", "STUDIO"), ("14_tfnis", "TFNIS")]:
        shutil.copyfile(ROOT / "docs" / (src + ".md"), folder / (dst + ".md"))
    (folder / "models").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "models/README.md", folder / "models/README.md")
    (folder / "TFNIS.cmd").write_text(
        '@cd /d "%~dp0"\n@"%~dp0RobotArm.exe" --festival\n', encoding="ascii", newline="\r\n"
    )


def package(folder, output):
    archive = output / (NAME + ".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(folder.parent))
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".sha256").write_text(digest + "\n", encoding="ascii")
    return archive


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Wymagany Windows i 64-bitowy Python.")

    def run(*args):
        print(">>> python", *args, flush=True)
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)

    run("-m", "pip", "check")
    require()
    run("-m", "pytest", "-q", "tests")
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp)
        stamp(stage / "build.json")
        run(
            "-m",
            "PyInstaller",
            "--clean",
            "--onedir",
            "--windowed",
            "--name",
            "RobotArm",
            "--paths",
            ".",
            "--distpath",
            str(stage / "dist"),
            "--workpath",
            str(stage / "build"),
            "--specpath",
            str(stage),
            "--add-data",
            f"{ROOT / 'host/config.yaml'};host",
            "--add-data",
            f"{stage / 'build.json'};host",
            "--add-data",
            f"{ROOT / 'hardware/stl'};hardware/stl",
            "--add-data",
            f"{ROOT / 'tests/data/przyklad_dlon.npy'};tests/data",
            "--collect-all",
            "mediapipe",
            str(ROOT / "tools/studio_entry.py"),
        )
        folder = stage / "dist/RobotArm"
        resources(folder)
        archive = package(folder, stage)
        target = stage / "Próba Studio"
        with zipfile.ZipFile(archive) as z:
            z.extractall(target)
        subprocess.run(
            [str(target / "RobotArm/RobotArm.exe"), "--check"], cwd=target, timeout=180, check=True
        )
        for file in (archive, archive.with_suffix(".sha256")):
            file.replace(ROOT / file.name)
    print("Gotowe", ROOT / archive.name)


if __name__ == "__main__":
    main()

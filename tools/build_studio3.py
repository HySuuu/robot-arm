"""Build from the repository root, then exercise the unpacked executable."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

from studio3 import __version__


def main():
    if tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"]["version"] != __version__:
        raise ValueError("Niezgodna wersja Studio")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--windowed",
            "--name",
            "Studio3",
            "--specpath",
            "build",
            "--paths",
            ".",
            "--add-data",
            str(Path("host/config.yaml").resolve()) + ":host",
            "--add-data",
            str(Path("hardware/stl").resolve()) + ":hardware/stl",
            "--collect-all",
            "glcontext",
            "--collect-all",
            "moderngl",
            "--exclude-module",
            "pybullet",
            "--exclude-module",
            "mediapipe",
            "tools/studio3_entry.py",
        ],
        check=True,
    )
    package = shutil.make_archive(f"dist/Studio3-{__version__}", "zip", "dist", "Studio3")
    with tempfile.TemporaryDirectory() as folder:
        shutil.unpack_archive(package, folder)
        exe = Path(folder) / "Studio3" / ("Studio3.exe" if sys.platform == "win32" else "Studio3")
        exe.chmod(0o755)
        subprocess.run([exe, "--cpu", "--smoke"], cwd=folder, timeout=90, check=True)
        if not (Path(folder) / "smoke.robotarm").is_file():
            raise RuntimeError("Brak wyniku testu EXE")


if __name__ == "__main__":
    main()

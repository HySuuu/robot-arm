"""Build from the repository root, then exercise the unpacked executable."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib

from host.build_info import stamp
from studio3 import __version__
from studio3.release import digest, verify
from tools.release_gate import require
from tools.studio3_package import assemble

KEEP = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
        "HOME", "DISPLAY", "QT_QPA_PLATFORM", "LIBGL_ALWAYS_SOFTWARE")  # fmt: skip


def bare(env):
    """Środowisko bez Pythona, bibliotek i narzędzi z komputera, na którym powstał pakiet."""
    clean = {k: v for k, v in env.items() if k.upper() in KEEP}
    root = env.get("SystemRoot") or env.get("SYSTEMROOT")
    clean["PATH"] = f"{root}\\System32;{root}" if root else "/usr/bin:/bin"
    return clean


def main():
    if tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"]["version"] != __version__:
        raise ValueError("Niezgodna wersja Studio")
    require()
    Path("build").mkdir(exist_ok=True)
    info = stamp(Path("build/build.json"))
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
            "--add-data",
            str(Path("build/build.json").resolve()) + ":host",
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
    count = assemble(Path("dist/Studio3"), sys.platform == "win32")
    package = shutil.make_archive(f"dist/Studio3-{__version__}", "zip", "dist", "Studio3")
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder) / "Próba Studio"
        shutil.unpack_archive(package, folder)
        exe = folder / "Studio3" / ("Studio3.exe" if sys.platform == "win32" else "Studio3")
        if verify(exe.parent) != count:
            raise RuntimeError("Niezgodna zawartość ZIP")
        exe.chmod(0o755)
        subprocess.run([exe, "--cpu", "--smoke"], cwd=folder, env=bare(os.environ), timeout=90, check=True)
        if (folder / "smoke.ok").read_text("ascii") != __version__ or not (
            folder / "smoke.robotarm"
        ).is_file():
            raise RuntimeError("Brak wyniku testu EXE")
        if json.loads((folder / "smoke.json").read_text("utf8")) != asdict(info):
            raise RuntimeError("EXE podaje inny commit niż budowa")

    checksum = digest(Path(package))
    Path(package + ".sha256").write_text(checksum + "\n", encoding="ascii")
    Path(package + ".json").write_text(
        json.dumps(
            dict(
                version=__version__,
                system=sys.platform,
                files=count,
                sha256=checksum,
                smoke="ok",
                build=asdict(info),
            ),
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    main()

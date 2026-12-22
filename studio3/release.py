"""Integrity checks for the extracted Studio distribution."""

import hashlib
import json
from pathlib import Path

from . import __version__

INDEX = "manifest.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    return {
        p.relative_to(root).as_posix(): digest(p)
        for p in sorted(root.rglob("*"))
        if p.is_file() and p != root / INDEX
    }


def verify(root):
    index = json.loads((root / INDEX).read_text("utf8"))
    if not isinstance(index, dict) or index.get("version") != __version__:
        raise ValueError("Niezgodna wersja pakietu")
    files = index.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("Brak listy plików")
    issues = []
    root = root.resolve()
    for name, expected in files.items():
        path = (root / Path(name)).resolve()
        if not path.is_relative_to(root) or path == root:
            raise ValueError("Błędna ścieżka w manifeście")
        if not path.is_file():
            issues.append("Brak • " + name)
        elif digest(path) != expected:
            issues.append("Zmieniono • " + name)
    if issues:
        raise ValueError("\n".join(issues[:15]) + f"\nLiczba problemów: {len(issues)}")
    return len(files)

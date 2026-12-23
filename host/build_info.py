"""Wersja, commit i czas budowy. Pakiet ma je zapisane, w źródłach commit podaje Git."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from functools import cache
import json
from pathlib import Path
import platform
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
STAMP = Path(__file__).with_name("build.json")


@dataclass(frozen=True)
class BuildInfo:
    commit: str = ""  # pełny SHA albo pusty tekst, gdy brak repozytorium
    dirty: bool = False  # źródła różnią się od commita
    built: str = ""  # czas budowy w UTC, pusty przy uruchomieniu ze źródeł
    python: str = ""
    system: str = ""

    def __post_init__(self):
        texts = (self.commit, self.built, self.python, self.system)
        if not all(isinstance(t, str) for t in texts) or not isinstance(self.dirty, bool):
            raise ValueError("Niepoprawne dane wydania")
        if self.commit and not re.fullmatch(r"[0-9a-f]{40}", self.commit):
            raise ValueError("Niepoprawny SHA commita")

    @property
    def short(self) -> str:
        """Krótki SHA do tytułu okna. Plus oznacza zmiany względem commita."""
        return self.commit[:8] + "+" * self.dirty if self.commit else "bez commita"

    def lines(self, version: str) -> list[str]:
        return [
            f"Wersja {version}",
            f"Commit {self.commit or 'nieznany, brak repozytorium Git'}",
            *(["Źródła mają zmiany, których nie ma w tym commicie"] if self.dirty else []),
            f"Zbudowano {self.built}" if self.built else "Uruchomiono ze źródeł",
            *([f"Python {self.python}, {self.system}"] if self.python else []),
        ]


def git(*args, root=ROOT):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # bez migającej konsoli na Windows
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", timeout=5, check=True, creationflags=flags
    ).stdout.strip()


def from_git(root: Path = ROOT) -> BuildInfo:
    """Stan repozytorium. Kopia bez katalogu .git albo bez programu git nie ma commita."""
    here = dict(python=platform.python_version(), system=platform.platform())
    # Bez tego sprawdzenia git znalazłby obce repozytorium w katalogu nadrzędnym.
    if not (root / ".git").exists():
        return BuildInfo(**here)
    try:
        commit = git("rev-parse", "HEAD", root=root)
        return BuildInfo(commit, bool(git("status", "--porcelain", root=root)), **here)
    except (OSError, ValueError, subprocess.SubprocessError):
        return BuildInfo(**here)


@cache
def read(path: Path = STAMP) -> BuildInfo:
    """Dane z pakietu, a w źródłach z Gita. Uszkodzony zapis nie blokuje startu, commit jest wtedy nieznany."""
    if not path.is_file():
        return from_git()
    try:
        return BuildInfo(**json.loads(path.read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError):
        return BuildInfo()


def stamp(path: Path, root: Path = ROOT) -> BuildInfo:
    """Zapisuje dane bieżącej budowy do pakietu."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    info = BuildInfo(**{**asdict(from_git(root)), "built": now})
    path.write_text(json.dumps(asdict(info), indent=2), encoding="utf-8")
    return info

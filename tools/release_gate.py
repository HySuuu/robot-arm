"""Kontrole, bez których nie powstaje pakiet: kosztorys R7, dokumenty, konfiguracja firmware i pliki STL.

python -m tools.release_gate
"""

from pathlib import Path
import subprocess
import sys

from host.build_info import from_git
from tools.check_documents import check

ROOT = Path(__file__).resolve().parents[1]


def problems(root=ROOT):
    """Lista powodów, dla których wydanie ma się zatrzymać. Pusta oznacza zgodę."""
    try:
        found = list(check(root))
    except (OSError, KeyError, ValueError, IndexError, AttributeError, SyntaxError) as exc:
        # Brak pliku lub uszkodzony arkusz także blokuje wydanie.
        found = [f"Kontrola dokumentów przerwana: {type(exc).__name__}: {exc}"]
    for args in (["-m", "tools.audit_r2"], ["tools/sync_config.py", "--check"]):
        run = subprocess.run(
            [sys.executable, *args], cwd=root, capture_output=True, encoding="utf-8", errors="replace"
        )
        if run.returncode:
            found.append(f"{args[-1]} • " + (run.stderr.strip() or run.stdout.strip())[-1500:])
    return found


def require(root=ROOT):
    if found := problems(root):
        raise SystemExit("Wydanie zatrzymane:\n" + "\n".join(found))


def main():
    require()
    info = from_git()
    print(f"Kontrola wydania bez uwag, commit {info.short}")


if __name__ == "__main__":
    main()

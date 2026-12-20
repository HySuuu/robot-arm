"""Generator firmware/arm_controller/config.h na podstawie host/config.yaml.

Zapewnia pełną zgodność limitów kątów, pozycji spoczynkowej, watchdoga, kierunku chwytaka
oraz kalibracji impulsów PWM między programem na laptopie a firmware Arduino.

Użycie:
    python tools/sync_config.py           # generuje firmware/arm_controller/config.h
    python tools/sync_config.py --check   # sprawdza, czy plik jest aktualny (kod wyjścia 0/1)
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from host.config import DEFAULT_CONFIG_PATH  # noqa: E402
from host.config.header import DEFAULT_HEADER_PATH, render_config_header, sync_config  # noqa: E402

__all__ = ["DEFAULT_HEADER_PATH", "render_config_header", "sync_config"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Synchronizuje firmware/arm_controller/config.h z host/config.yaml."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_HEADER_PATH)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Tylko sprawdź, czy config.h jest aktualny (nie zapisuj)",
    )
    args = parser.parse_args(argv)

    ok = sync_config(args.config, args.out, check_only=args.check)
    if args.out == DEFAULT_HEADER_PATH:
        service = REPO_ROOT / "tools" / "servo_setup" / "config.h"
        ok = sync_config(args.config, service, check_only=args.check) and ok
    if args.check:
        if ok:
            print(f"[OK] {args.out} jest zgodny z {args.config}.")
            return 0
        print(
            f"[BŁĄD] Nagłówek sterownika lub serwisu nie jest zsynchronizowany z {args.config}. "
            "Uruchom: python tools/sync_config.py",
            file=sys.stderr,
        )
        return 1

    print(f"[OK] Wygenerowano {args.out} z {args.config}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

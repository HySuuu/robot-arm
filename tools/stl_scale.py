"""Ostrzega o plikach STL zapisanych w innej jednostce niż milimetry. Nie zmienia plików.

python -m tools.stl_scale hardware/stl/*.stl
python -m tools.stl_scale nowa_czesc.stl --reference wzor.stl

Kod wyjścia 1 oznacza ostrzeżenie, a 2 plik, którego nie można odczytać.
"""

import argparse
from pathlib import Path

from studio3.stl_scale import check


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--reference", type=Path, help="Plik o znanej skali")
    args = parser.parse_args(argv)
    bad = 0
    for path in args.files:
        # Powłoka Windows nie rozwija gwiazdki.
        for item in sorted(path.parent.glob(path.name)) if "*" in path.name else [path]:
            try:
                found = check(item, args.reference)
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            print(found.text())
            bad += not found.ok
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

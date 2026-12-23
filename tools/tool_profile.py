"""Profile narzędzi: sprawdzenie, porównanie, kalibracja TCP i eksport. Nie łączy się z Uno.

python -m tools.tool_profile lista
python -m tools.tool_profile sprawdz profil.json
python -m tools.tool_profile zapisz adaptacyjny moj_profil.json
python -m tools.tool_profile kalibruj punkty.csv --profil jenga --folder wyniki
python -m tools.tool_profile schemat profil.schema.json

Arkusz punktów: docs/punkty_tcp.csv, opis: docs/60_narzedzia.md.
"""

import argparse
import json
from pathlib import Path

from host.config import load_config
from host.config.tools import BUILTIN, SCHEMA, TASKS, conflicts, dumps, read
from host.simulation import tcp
from host.simulation.tooling import verify


def find(name):
    return BUILTIN[name] if name in BUILTIN else read(Path(name))


def describe(tool):
    print(tool.label, "•", tool.fingerprint[:12])
    for name, value, unit in tcp.rows(tool)[4:]:
        print(f"  {name}: {value} {unit}".rstrip())
    for key, task in TASKS.items():
        found = conflicts(tool, key)
        print(f"  {task.name}: {'; '.join(found) if found else 'tak'}")


def create(path, text):
    """Nie nadpisuje istniejących plików."""
    with open(path, "x", encoding="utf-8", newline="\n") as file:
        file.write(text)
    print("Zapisano", path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    command = parser.add_subparsers(dest="command", required=True)
    command.add_parser("lista")
    command.add_parser("sprawdz").add_argument("profil")
    save = command.add_parser("zapisz")
    save.add_argument("profil")
    save.add_argument("plik", type=Path)
    command.add_parser("schemat").add_argument("plik", type=Path)
    fit = command.add_parser("kalibruj")
    fit.add_argument("punkty", type=Path)
    fit.add_argument("--profil", default="jenga")
    fit.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "lista":
            for tool in BUILTIN.values():
                describe(tool)
        elif args.command == "sprawdz":
            tool = find(args.profil)
            verify(tool)
            describe(tool)
        elif args.command == "zapisz":
            create(args.plik, dumps(find(args.profil)))
        elif args.command == "schemat":
            create(args.plik, json.dumps(SCHEMA, ensure_ascii=False, indent=2) + "\n")
        else:
            result = tcp.solve(tcp.read(args.punkty), load_config())
            tool = tcp.calibrated(find(args.profil), result)
            args.folder.mkdir(parents=True, exist_ok=True)
            stem = args.folder / f"{tool.id}-v{tool.revision}"
            create(stem.with_suffix(".json"), dumps(tool))
            create(stem.with_suffix(".csv"), tcp.table(tool, result))
            print(f"TCP {', '.join(f'{v:.2f}' for v in tool.offset)} mm • RMS {result.rms:.2f} mm")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

"""Kontrola zależności lokalnych, materiałów R2 i odsyłaczy dokumentacji."""

import ast
import csv
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def modules():
    return {
        ".".join(p.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__"): p
        for folder in ("host", "tools", "tests")
        for p in (ROOT / folder).rglob("*.py")
    }


def imports(name, path):
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            if node.module:
                yield base
            else:
                yield from (base + "." + alias.name for alias in node.names)


def audit():
    files = modules()
    graph = {}
    for name, path in files.items():
        local = {x for x in imports(name, path) if x.split(".")[0] in ("host", "tools", "tests")}
        graph[name] = local
        for dep in local:
            if dep not in files and dep not in {"tools", "tests"}:
                yield f"{name} → brak {dep}"
            if name.startswith("host.") and dep.split(".")[0] != "host":
                yield f"{name} → {dep}"
            if name.startswith("host.simulation.") and dep.startswith(("host.ui", "host.studio")):
                yield f"{name} → {dep}"
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        yield str(exc)
    with (ROOT / "docs/kompletacja.csv").open(encoding="utf-8-sig") as src:
        names = [row[1] for row in csv.reader(src, delimiter=";") if len(row) >= 2 and row[1].endswith(".stl")]
    meshes = {p.name for p in (ROOT / "hardware/stl").glob("*.stl")}
    if set(names) != meshes or len(names) != len(meshes):
        yield f"Kompletacja STL • {sorted(set(names) ^ meshes)} lub duplikat"
    for doc in [ROOT / "README.md", *ROOT.glob("docs/*.md")]:
        for link in re.findall(r"\]\(([^ )]+)\)", doc.read_text(encoding="utf-8")):
            if "://" not in link and not (doc.parent / link.split("#")[0]).exists():
                yield f"{doc.name} → {link}"


if __name__ == "__main__":
    errors = list(audit())
    print(f"Moduły Python • {len(modules())}, problemy • {len(errors)}")
    if errors:
        raise SystemExit("\n".join(errors))

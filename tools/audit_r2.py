"""Kontrola zależności lokalnych, materiałów R2 i odsyłaczy dokumentacji."""

import ast
import csv
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ("host", "studio3", "tools", "tests")


def modules():
    return {
        ".".join(p.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__"): p
        for folder in LOCAL
        for p in (ROOT / folder).rglob("*.py")
    }


def parse(path):
    return ast.parse(path.read_text(encoding="utf-8-sig"))


def nodes(tree, deferred):
    """Walk the syntax tree, optionally skipping function bodies, which run after loading."""
    yield tree
    for child in ast.iter_child_nodes(tree):
        if deferred or not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            yield from nodes(child, deferred)


def imports(name, path, deferred=True):
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    for node in nodes(parse(path), deferred):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            if node.module:
                yield base
            else:
                yield from (base + "." + alias.name for alias in node.names)


def attribute(dep, files):
    """Tell whether `from package import name` refers to a value assigned in the package."""
    package, _, name = dep.rpartition(".")
    return package in files and any(
        isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
        for node in parse(files[package]).body
    )


def test_module(name):
    return name.split(".")[0] == "tests" or name.rpartition(".")[2].startswith("test_")


def audit():
    files = modules()
    graph = {}
    for name, path in files.items():
        local = {x for x in imports(name, path) if x.split(".")[0] in LOCAL}
        graph[name] = local
        if name.split(".")[0] == "studio3":
            # Studio 3 opens dialogs through imports inside functions, so only loading order must be acyclic.
            graph[name] = local.intersection(imports(name, path, deferred=False))
        for dep in local:
            if dep not in files and dep not in {"tools", "tests"} and not attribute(dep, files):
                yield f"{name} → brak {dep}"
            if name.startswith("studio3") and not test_module(name):
                if dep.split(".")[0] == "tools" or test_module(dep):
                    yield f"{name} → {dep}"
            if name.startswith("host.") and dep.split(".")[0] != "host":
                yield f"{name} → {dep}"
            if name.startswith("host.simulation.") and dep.startswith(("host.ui", "host.studio")):
                yield f"{name} → {dep}"
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        yield str(exc)
    with (ROOT / "docs/kompletacja.csv").open(encoding="utf-8-sig") as src:
        names = [
            row[1] for row in csv.reader(src, delimiter=";") if len(row) >= 2 and row[1].endswith(".stl")
        ]
    meshes = {p.name for p in (ROOT / "hardware/stl").glob("*.stl")}
    if set(names) != meshes or len(names) != len(meshes):
        yield f"Kompletacja STL • {sorted(set(names) ^ meshes)} lub duplikat"
    for doc in [ROOT / "README.md", *ROOT.glob("docs/*.md")]:
        for link in re.findall(r"\]\(([^ )]+)\)", doc.read_text(encoding="utf-8")):
            if "://" not in link and not (doc.parent / link.split("#")[0]).exists():
                yield f"{doc.name} → {link}"


if __name__ == "__main__":
    errors = list(audit())
    print(f"Python modules: {len(modules())}, issues: {len(errors)}")
    if errors:
        raise SystemExit("\n".join(errors))

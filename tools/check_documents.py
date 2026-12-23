"""Zgodność BOM, kosztorysu, karty kompletacji, schematu i konfiguracji z arkuszem R7."""

import csv
import hashlib
from pathlib import Path
import re
from xml.etree import ElementTree
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
R7 = "docs/Botland_R7.xlsx"
# Suma produktów, ilości i cen z arkusza Botland. Nowa rewizja zakupów wymaga świadomej zmiany.
# Ceny w arkuszu Drobne można uzupełniać bez zmiany tej sumy.
R7_SHA256 = "bc4c3545f5262927ef41f8537125757e6bea510fbfe4f635b33dbc16bd19e830"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
STALE = re.compile(r"5 V\s*/\s*4 A|5 V DC\s*/\s*4 A|zasilacz 4 A|IRS-201-1A|590,82 zł|605,82 zł", re.I)
SERVOS = {0: "MG946R", 1: "LF-20MG", 2: "LF-20MG", 3: "MG946R", 4: "MG-90S", 5: "MG-90S"}


def money(value):
    return f"{value:.2f} zł".replace(".", ",")


def cells_of(path, number):
    """Return every worksheet row as a mapping of column letters to text."""
    with zipfile.ZipFile(path) as z:
        sheet = ElementTree.fromstring(z.read(f"xl/worksheets/sheet{number}.xml"))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in item.iterfind(".//s:t", NS)) for item in root]
    for row in sheet.iterfind(".//s:row", NS):
        cells = {}
        for cell in row.iterfind("s:c", NS):
            value = cell.findtext("s:v", namespaces=NS)
            if cell.get("t") == "s":
                value = shared[int(value)]
            elif cell.get("t") == "inlineStr":
                value = "".join(t.text or "" for t in cell.iterfind(".//s:t", NS))
            cells[re.match(r"[A-Z]+", cell.get("r")).group()] = value
        yield cells


def small_parts(path):
    """Read names and quantities from the second worksheet, between its header and the totals."""
    rows = [(c.get("A"), c.get("B")) for c in cells_of(path, 2)][2:]
    return [row for row in rows if row[1]]


def purchases(path):
    """Read products, quantities and unit prices from the first worksheet."""
    rows = []
    for cells in cells_of(path, 1):
        try:
            rows.append((cells["A"].strip(), int(cells["C"]), float(cells["D"])))
        except (KeyError, TypeError, ValueError):
            continue
    return rows


def table(text, columns):
    """Return the selected columns of every Markdown table row."""
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > max(columns):
            yield tuple(cells[i] for i in columns)


def check(root=ROOT):
    source = root / R7
    rows = purchases(source)
    if hashlib.sha256(repr(rows).encode()).hexdigest() != R7_SHA256:
        yield f"{R7} • arkusz Botland różni się od zatwierdzonego R7"
    if not rows:
        yield f"{R7} • brak pozycji"
    total = money(sum(q * p for _, q, p in rows))
    expected = [(name, str(q), money(p), money(q * p)) for name, q, p in rows]

    def read(name):
        return (root / name).read_text(encoding="utf-8-sig")

    for name, columns in (("docs/07_kosztorys.md", (0, 1, 2, 3)), ("docs/02_bom.md", (1, 2, 3, 4))):
        text = read(name)
        found = [r for r in table(text, columns) if r[3].endswith(" zł") and r[1]]
        if found != expected:
            yield f"{name} • tabela zakupów niezgodna z R7: {sorted(set(found) ^ set(expected))}"
        if f"**{total}**" not in text:
            yield f"{name} • brak sumy {total}"
    section = read("docs/02_bom.md").partition("## Do dokupienia (drobne)")[2].partition("\n## ")[0]
    if list(table(section, (0, 1)))[2:] != small_parts(source):
        yield "docs/02_bom.md • drobne części niezgodne z arkuszem Drobne"
    card = [r for r in csv.reader(read("docs/kompletacja.csv").splitlines(), delimiter=";") if r]
    if any(len(r) != 6 for r in card):
        yield "docs/kompletacja.csv • każdy wiersz musi mieć 6 kolumn"
    elif [(r[1], r[2], r[5]) for r in card if r[0] == "Zakupy"] != [(n, q, v) for n, q, _, v in expected]:
        yield "docs/kompletacja.csv • zakupy niezgodne z R7"

    power = yaml.safe_load(read("host/config.yaml"))["power"]
    products = " | ".join(name for name, _, _ in rows)
    supply = f"{power['supply']}, {power['voltage_v']:g} V, {power['supply_a']:g} A"
    if supply not in products:
        yield f"host/config.yaml • zasilacz {supply} niezgodny z R7"
    if not re.search(rf"IRS-101-8C/D[^|]* {power['switch_a']:g} A\b", products):
        yield "host/config.yaml • prąd wyłącznika niezgodny z R7"

    drawing = re.sub(r"<[^>]+>", "\n", read("docs/schemat_polaczen.svg"))
    wiring = read("docs/05_elektronika.md")
    for text in (
        power["supply"],
        f"{power['voltage_v']:g} V DC, {power['supply_a']:g} A",
        f"maks. {power['driver_a']:g} A",
        "IRS-101-8C/D",
        *(f"SERWO {ch}: {model}" for ch, model in SERVOS.items()),
    ):
        if text not in drawing:
            yield f"docs/schemat_polaczen.svg • brak {text}"
    channels = {r[0]: r[1] for r in table(wiring, (0, 2)) if r[0].isdigit()}
    if channels != {str(ch): model for ch, model in SERVOS.items()}:
        yield "docs/05_elektronika.md • tabela kanałów niezgodna ze schematem"

    files = [root / "README.md", *(root / "docs").glob("*.md"), *(root / "docs").glob("*.csv")]
    files += [root / "docs/schemat_polaczen.svg", root / "host/config.yaml"]
    files += [*(root / "firmware").rglob("*.md"), *(root / "firmware").rglob("*.ino")]
    for path in files:
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if STALE.search(line) and "historyczn" not in line:
                yield f"{path.relative_to(root).as_posix()}:{number} • nieaktualne dane: {line.strip()[:80]}"


if __name__ == "__main__":
    issues = list(check())
    print(f"Dokumentacja R7, niezgodności: {len(issues)}")
    if issues:
        raise SystemExit("\n".join(issues))

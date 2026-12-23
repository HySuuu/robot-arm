"""Instrukcja techniczna w PDF z rozdziałów docs. Wymaga pandoc oraz Chrome albo Edge."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DIAGRAM = DOCS / "schemat_polaczen.svg"
OUTPUT = DOCS / "instrukcja_techniczna.pdf"
REPO = "https://github.com/HySuuu/robot-arm/blob/main/"
CHAPTERS = (
    "82_bezpieczenstwo",
    "02_bom",
    "03_druk",
    "36_plyta",
    "04_montaz",
    "05_elektronika",
    "78_instalacja",
    "79_pierwsze_uruchomienie",
    "80_kalibracja",
    "81_obsluga_studio",
    "60_narzedzia",
    "84_otwarte_pomiary",
    "76_odbior_koncowy",
)
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
STYLE = """
@page{size:A4;margin:16mm 16mm 18mm;@bottom-right{content:counter(page);font:9pt sans-serif;color:#555}
@bottom-left{content:"Ramię robota RA-P02";font:9pt sans-serif;color:#555}}
body{font:10.5pt/1.45 "DejaVu Sans","Segoe UI",sans-serif;color:#1b1f24;margin:0}
h1{font-size:19pt;break-before:page;margin:0 0 5mm;border-bottom:1.5pt solid #1f5f8b;padding-bottom:2mm}
h2{font-size:13.5pt;margin:7mm 0 2mm;break-after:avoid}h3{font-size:11.5pt;break-after:avoid}
#okladka{height:240mm;display:flex;flex-direction:column;justify-content:center}
#okladka h1{break-before:auto;font-size:30pt;border:0}#okladka img{max-height:120mm;object-fit:contain}
.uwaga{border:1.5pt solid #a33;padding:4mm;margin-top:8mm}
table{border-collapse:collapse;width:100%;font-size:8.8pt;margin:3mm 0}tr{break-inside:avoid}
th,td{border:.5pt solid #b8c0c8;padding:1.2mm 1.8mm;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#e9eff4}img{max-width:100%;max-height:115mm;display:block;margin:3mm auto;break-inside:avoid}
pre{background:#f3f5f7;padding:2.5mm;font-size:8.3pt;white-space:pre-wrap;overflow-wrap:anywhere}
code{font-family:"DejaVu Sans Mono",Consolas,monospace;font-size:.9em}a{color:#1f5f8b;text-decoration:none}
nav ol{line-height:1.9}li:has(input){list-style:none;margin-left:-5mm}
@page poziomo{size:A4 landscape;margin:8mm}.schemat{page:poziomo;break-before:page}
.schemat img{max-height:185mm;width:100%;object-fit:contain;margin:0}
"""


def text(name):
    return (DOCS / f"{name}.md").read_text(encoding="utf-8")


def images():
    found = {DOCS / m[3] for name in CHAPTERS for m in LINK.finditer(text(name)) if m[1]}
    return sorted(found | {DOCS / "img/r2_15_przewody.png", DIAGRAM})


def source_hash():
    """Skrót źródeł, zapisany na okładce i w tytule PDF."""
    total = hashlib.sha256()
    for name in CHAPTERS:
        total.update(text(name).encode())
    for path in images():
        data = path.read_bytes()
        # Git na Windows może zmienić końce linii w SVG.
        total.update(data.replace(b"\r\n", b"\n") if path.suffix == ".svg" else data)
    return total.hexdigest()[:12]


def title():
    return f"Ramię robota • instrukcja techniczna • {source_hash()}"


def rewrite(source):
    """Rozdziały wskazują na siebie w PDF, a pozostałe pliki na repozytorium."""

    def swap(match):
        mark, label, target = match.groups()
        if target.startswith("http"):
            return match[0]
        path, _, anchor = target.partition("#")
        if mark:
            return f"![{label}]({(DOCS / path).as_uri()})"
        if not path:
            return label
        full = (DOCS / path).resolve()
        if full.parent == DOCS and full.stem in CHAPTERS and full.suffix == ".md":
            return f"[{label}](#r{full.stem})"
        return f"[{label}]({REPO}{full.relative_to(ROOT).as_posix()}{'#' + anchor if anchor else ''})"

    return LINK.sub(swap, source)


def heading(name):
    first = text(name).splitlines()[0].removeprefix("# ")
    return re.sub(r"\s*•\s*[\d–, ]+$", "", first)


def html():
    toc, body = [], []
    for number, name in enumerate(CHAPTERS, 1):
        label = heading(name)
        toc.append(f'<li><a href="#r{name}">{label}</a></li>')
        rest = text(name).split("\n", 1)[1]
        page = subprocess.run(
            ["pandoc", "-f", "gfm-autolink_bare_uris", "-t", "html"],
            input=rewrite(rest),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout
        # Nagłówki rozdziałów powtarzają się, dlatego kotwice zostają tylko na ich początku.
        page = re.sub(r'(<h\d) id="[^"]*"', r"\1", page)
        if name == "05_elektronika":
            page += (
                f'<section class="schemat"><img src="{DIAGRAM.as_uri()}" alt="Schemat połączeń"></section>'
            )
        body.append(f'<h1 id="r{name}">{number}. {label}</h1>\n{page}')
    cover = (DOCS / "img/r2_15_przewody.png").as_uri()
    return (
        f'<!doctype html><html lang="pl"><meta charset="utf-8"><title>{title()}</title><style>{STYLE}</style>'
        f'<section id="okladka"><h1>Ramię robota</h1><p>Instrukcja techniczna, kosztorys R7, płyta RA-P02</p>'
        f'<img src="{cover}" alt=""><p>Źródła: {source_hash()}</p>'
        '<p class="uwaga"><b>Prototyp nie jest odebrany.</b> Strony 230 V nie wolno włączać bez protokołu osoby '
        "z uprawnieniami. STOP programowy i wyłącznik roboczy nie są wyłącznikiem awaryjnym.</p></section>"
        f"<nav><h1>Spis treści</h1><ol>{''.join(toc)}</ol></nav>{''.join(body)}</html>"
    )


def browser(path=None):
    names = ("google-chrome", "chromium", "chrome", "msedge", "microsoft-edge")
    windows = (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    )
    found = path or next(filter(None, map(shutil.which, names)), None)
    found = found or next((p for p in windows if Path(p).is_file()), None)
    if not found:
        raise SystemExit("Nie znaleziono Chrome ani Edge. Podaj program przez --przegladarka.")
    return found


def build(output, program=None):
    if not shutil.which("pandoc"):
        raise SystemExit("Brakuje programu pandoc: https://pandoc.org")
    program = browser(program)
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder, "instrukcja.html")
        page.write_text(html(), encoding="utf-8")
        subprocess.run(
            [
                program,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--allow-file-access-from-files",
                f"--user-data-dir={folder}/profil",
                "--no-pdf-header-footer",
                f"--print-to-pdf={Path(output).resolve()}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=240,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wyjscie", nargs="?", default=OUTPUT)
    parser.add_argument("--przegladarka")
    args = parser.parse_args()
    build(args.wyjscie, args.przegladarka)
    print(f"Zapisano {args.wyjscie}, źródła {source_hash()}")

"""Wybór narzędzia, kreator TCP i eksport kalibracji. Okna nie wysyłają komend do ramienia."""

from html import escape

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from host.config.fitting import equip
from host.config.tools import BUILTIN, JENGA, TASKS, conflicts, document, dumps, read
from host.simulation import tcp
from host.simulation.tooling import verify

from .export import write
from .screens import Dialog, rescue

AXES = ["Podstawa °", "Bark °", "Łokieć °", "Nadgarstek °", "Obrót °"]


def pdf(tool, fit=None):
    """Strona A4 z parametrami i błędami."""
    cells = "".join(
        f"<tr><td>{escape(name)}</td><td>{escape(str(value))}</td><td>{escape(unit)}</td></tr>"
        for name, value, unit in tcp.rows(tool, fit)
    )
    text = QTextDocument()
    text.setHtml(
        f"<h2>Kalibracja narzędzia • {escape(tool.name)}</h2><table cellpadding='4'>{cells}</table>"
        "<p>TCP wyznaczono z kątów zadanych serw. Ramię nie ma czujników położenia.</p>"
    )
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setResolution(96)
    text.print_(writer)
    del writer
    return bytes(buffer.data())


def export(path, tool, fit=None):
    """Format według rozszerzenia: JSON to pełny profil, CSV i PDF to parametry z błędami."""
    kind = str(path).lower().rsplit(".", 1)[-1]
    if kind == "json":
        data = dumps(tool).encode()
    elif kind == "csv":
        data = tcp.table(tool, fit).encode("utf-8-sig")
    elif kind == "pdf":
        data = pdf(tool, fit)
    else:
        raise ValueError("Wybierz plik JSON, CSV lub PDF")
    write(path, [data])


def ask_export(parent, w, tool, fit=None):
    path, chosen = QFileDialog.getSaveFileName(
        parent, "Kalibracja narzędzia", f"{tool.id}-v{tool.revision}.json", "JSON (*.json);;CSV (*.csv);;PDF (*.pdf)"
    )
    if path:
        if "." not in path.replace("\\", "/").rsplit("/", 1)[-1]:
            path += "." + chosen.rsplit(".", 1)[-1].rstrip(")")
        w.guard(lambda: export(path, tool, fit))


class Tooling:
    """Aktywne narzędzie okna i ważność sekwencji."""

    def __init__(self, w):
        self.w = w
        self.made = w.cfg.tool.fingerprint  # narzędzie, dla którego powstały sekwencja i nagrania
        self.known = {tool.key: tool for tool in BUILTIN.values()}  # wczytane w tej sesji
        self.wizard = None
        menu = w.commands.menu("Narzędzie")
        add = w.commands.add
        add("tool.open", "Profile narzędzi…", self.open, menu)
        add("tool.wizard", "Kreator TCP…", self.calibrate, menu)
        add("tool.export", "Eksport kalibracji…", lambda: ask_export(w, w, w.cfg.tool), menu)
        self.approve = add("tool.accept", "Przyjmij sekwencję dla tego narzędzia…", self.confirm, menu)
        self.approve.setEnabled(False)

    @property
    def tool(self):
        return self.w.cfg.tool

    @property
    def stale(self):
        return self.made != self.tool.fingerprint

    def empty(self):
        """Program z samych poleceń względnych, np. Otwórz, nie zależy od TCP."""
        console = self.w.console
        fixed = any(op in ("Pozycja", "Oś") for op, _ in console.rows())
        return not (self.w.rows or console.clips or fixed)

    def begin(self):
        """Pierwszy wiersz lub nagranie pustego projektu powstaje dla bieżącego narzędzia."""
        if self.stale and self.empty():
            self.accept()

    def accept(self):
        self.made = self.tool.fingerprint
        self.approve.setEnabled(False)

    def confirm(self):
        text = "Kąty osi się nie zmienią, ale końcówka trafi w inne miejsca. Przyjąć sekwencję i nagrania?"
        if QMessageBox.question(self.w, "Narzędzie", text) == QMessageBox.Yes:
            self.accept()

    def check(self):
        if self.stale and not self.empty():
            raise ValueError(
                "Sekwencja powstała dla innego narzędzia. Popraw ją albo wybierz Narzędzie → Przyjmij sekwencję"
            )

    def state(self):
        """Pole projektu. Domyślny profil go nie zapisuje, więc plik otworzy też starsze Studio."""
        if self.tool == JENGA and not self.stale:
            return {}
        return {"tool": {"profile": document(self.tool), "made": self.made}}

    def restore(self, data):
        """Narzędzie z otwieranego projektu."""
        from .projects import read_tool

        tool, made = read_tool(data) if data else (JENGA, JENGA.fingerprint)
        if tool != self.tool:
            self.apply(tool)
        self.made = made
        self.approve.setEnabled(self.stale)

    def apply(self, tool):
        w = self.w
        w.motion.clear()
        w.motion.collision = None
        w.motion.show_hit.setEnabled(False)
        w.cfg = equip(w.cfg, tool)
        w.gesture_cfg = equip(w.gesture_cfg, tool)
        w.refresh.start()

    def use(self, tool):
        """Zmiana narzędzia usuwa plan i blokuje sekwencję przygotowaną dla poprzedniego."""
        w = self.w
        if any(d.isVisible() and d.property("busy") for d in w.findChildren(QDialog)):
            raise ValueError("Zamknij kreator TCP przed zmianą narzędzia")
        verify(tool)
        self.known[tool.key] = tool
        if tool == self.tool:
            return
        w.console.halt()
        w.stop()
        had = w.motion.trajectory is not None or w.motion.cloud is not None
        self.apply(tool)
        if self.empty():
            self.accept()
        self.approve.setEnabled(self.stale)
        notes = ["Usunięto plan"] if had else []
        notes += ["Sekwencja wymaga sprawdzenia"] if self.stale else []
        w.statusBar().showMessage("  •  ".join([f"Narzędzie: {tool.label}", *notes]), 12000)

    def open(self):
        self.w.console.halt()
        dialog = Profiles(self.w)
        dialog.exec()
        dialog.deleteLater()

    def calibrate(self):
        if self.wizard is None:
            self.wizard = Wizard(self.w)
            self.wizard.finished.connect(self.close)
        self.wizard.show()
        self.wizard.raise_()

    def close(self):
        self.wizard.deleteLater()
        self.wizard = None


class Profiles(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Studio   /   Profile narzędzi")
        self.resize(560, 560)
        root = QVBoxLayout(self)
        self.list = QComboBox()
        root.addWidget(self.list)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignTop)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.text, 1)
        row = QHBoxLayout()
        root.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.buttons = {}
        for title, fn in (
            ("Użyj", self.use),
            ("Wczytaj…", self.load),
            ("Eksport…", lambda: ask_export(self, w, self.selected)),
            ("Zamknij", self.reject),
        ):
            button = self.buttons[title] = QPushButton(title)
            button.clicked.connect(lambda _=False, f=fn: self.run(f))
            row.addWidget(button)
        self.buttons["Użyj"].setObjectName("primary")
        self.list.currentIndexChanged.connect(self.describe)
        self.fill(w.cfg.tool.key)

    @property
    def selected(self):
        return self.w.tooling.known[self.list.currentData()]

    def run(self, fn):
        try:
            fn()
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))

    def fill(self, current):
        known = self.w.tooling.known
        known[self.w.cfg.tool.key] = self.w.cfg.tool
        self.list.blockSignals(True)
        self.list.clear()
        for key, tool in known.items():
            self.list.addItem(tool.label, key)
        self.list.setCurrentIndex(self.list.findData(current))
        self.list.blockSignals(False)
        self.describe()

    def describe(self):
        tool = self.selected
        lines = [f"{name}: {value} {unit}".rstrip() for name, value, unit in tcp.rows(tool)[4:]]
        lines.append("")
        for key, task in TASKS.items():
            found = conflicts(tool, key)
            lines.append(f"{task.name}: {'; '.join(found) if found else 'tak'}")
        self.text.setText("\n".join(lines))
        self.status.setText("Aktywne" if tool == self.w.cfg.tool else "")

    def use(self):
        self.w.tooling.use(self.selected)
        self.describe()

    def load(self):
        path = QFileDialog.getOpenFileName(self, "Profil narzędzia", "", "JSON (*.json)")[0]
        if path:
            self.add(read(path))

    def add(self, tool):
        verify(tool)
        known = self.w.tooling.known
        if known.get(tool.key, tool) != tool:
            raise ValueError(f"Wersja {tool.revision} profilu {tool.id} ma już inną zawartość. Zwiększ numer wersji")
        known[tool.key] = tool
        self.fill(tool.key)


class Wizard(QWizard):
    """Trzy kroki: przygotowanie, pozy i wynik."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.fit = self.result_tool = None
        self.setProperty("busy", True)
        self.setWindowTitle("Studio   /   Kreator TCP")
        self.setWizardStyle(QWizard.ModernStyle)
        for button, text in (
            (QWizard.NextButton, "Dalej"),
            (QWizard.BackButton, "Wstecz"),
            (QWizard.FinishButton, "Zakończ"),
            (QWizard.CancelButton, "Anuluj"),
        ):
            self.setButtonText(button, text)
        self.addPage(self.intro())
        self.poses = Poses(w)
        self.addPage(self.poses)
        self.outcome = Outcome(self)
        self.addPage(self.outcome)
        self.resize(640, 480)

    def showEvent(self, event):
        super().showEvent(event)
        if not event.spontaneous():
            rescue(self, strict=True)

    def intro(self):
        page = QWizardPage()
        page.setTitle("Przygotowanie")
        text = QLabel(
            f"Narzędzie: {self.w.cfg.tool.label}\n\n"
            "Ustaw nieruchomy ostry punkt około 27–30 cm od osi podstawy i 10–12 cm nad płytą. Doprowadź do niego "
            f"środek końcówki co najmniej {tcp.MINIMUM} razy, za każdym razem z innym pochyleniem i obrotem osi 5. "
            "Zapisz kąty zadane osi 1–5.\n\n"
            "Do dotknięcia zbliżaj ramię krokami po 1° ze stanowiska serwisowego, z ręką przy wyłączniku. "
            "Do ćwiczeń możesz dodać pozycje modelu z suwaków.\n\n"
            "Błąd zera osi przechodzi częściowo na TCP, więc najpierw wykonaj kalibrację serw."
        )
        text.setWordWrap(True)
        QVBoxLayout(page).addWidget(text)
        return page

    def accept(self):
        tool = self.result_tool
        if tool is not None and self.outcome.use.isChecked():
            self.setProperty("busy", False)
            self.w.guard(lambda: self.w.tooling.use(tool))
        super().accept()


class Poses(QWizardPage):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.fit = None
        self.setTitle("Pozy z tym samym punktem")
        root = QVBoxLayout(self)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(AXES)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        root.addWidget(self.table)
        row = QHBoxLayout()
        root.addLayout(row)
        for title, fn in (
            ("Pusty wiersz", lambda: self.add([""] * 5)),
            ("Pozycja modelu", lambda: self.add(w.q[:5])),
            ("Wczytaj CSV…", self.load),
            ("Usuń", lambda: self.table.removeRow(self.table.currentRow())),
        ):
            button = QPushButton(title)
            button.clicked.connect(lambda _=False, f=fn: self.run(f))
            row.addWidget(button)
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)

    def run(self, fn):
        try:
            fn()
            self.status.setText("")
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))

    def add(self, q):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for i, value in enumerate(q[:5]):
            text = value if isinstance(value, str) else f"{value:g}"
            self.table.setItem(row, i, QTableWidgetItem(text))

    def load(self):
        path = QFileDialog.getOpenFileName(self, "Pozy", "", "CSV (*.csv)")[0]
        if path:
            for q in tcp.read(path):
                self.add(q)

    def values(self):
        result = []
        for row in range(self.table.rowCount()):
            cells = [(self.table.item(row, i) or QTableWidgetItem("")).text().strip() for i in range(5)]
            if not any(cells):
                continue
            try:
                result.append([float(c.replace(",", ".")) for c in cells] + [90.0])
            except ValueError:
                raise ValueError(f"Wiersz {row + 1}: wymagane pięć kątów") from None
        return result

    def validatePage(self):
        try:
            self.fit = tcp.solve(self.values(), self.w.cfg)
            self.wizard().result_tool = tcp.calibrated(self.w.cfg.tool, self.fit)
        except ValueError as exc:
            self.status.setText(str(exc))
            return False
        self.wizard().fit = self.fit
        return True


class Outcome(QWizardPage):
    def __init__(self, wizard):
        super().__init__()
        self.owner = wizard
        self.setTitle("Wynik")
        root = QVBoxLayout(self)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignTop)
        root.addWidget(self.text, 1)
        self.use = QCheckBox("Użyj po zakończeniu")
        root.addWidget(self.use)
        button = QPushButton("Eksport…")
        button.clicked.connect(lambda: ask_export(self, wizard.w, wizard.result_tool, wizard.fit))
        root.addWidget(button)

    def initializePage(self):
        fit, tool, old = self.owner.fit, self.owner.result_tool, self.owner.w.cfg.tool
        worst = max(range(len(fit.errors)), key=fit.errors.__getitem__)
        lines = [f"{tool.label}, liczba póz: {len(fit.errors)}", ""]
        for axis, now, before, std in zip("XYZ", tool.offset, old.offset, fit.std):
            lines.append(f"TCP {axis}   {now:.2f} mm   •   zmiana {now - before:+.2f}   •   niepewność ±{2 * std:.2f}")
        lines += [
            "",
            f"Błąd RMS {fit.rms:.2f} mm   •   największy {fit.errors[worst]:.2f} mm w pozie {worst + 1}",
            "Zmiana TCP usunie plan i oznaczy sekwencję do sprawdzenia.",
        ]
        self.text.setText("\n".join(lines))

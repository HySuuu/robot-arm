"""Karty debuggera w edytorze graficznym: praca krokowa, zmienne, ślad, punkty kontrolne i porównanie."""

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHeaderView,
    QInputDialog,
    QListWidget,
    QMenu,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from host.simulation.workbench import record

from .debugger import (
    BREAK,
    END,
    FAILED,
    Debugger,
    compare,
    describe,
    prepare,
    read_jsonl,
    replay,
    write_csv,
    write_jsonl,
)
from .export import write
from .flow import to_data

SHOWN = 500  # ostatnich instrukcji w tabeli śladu, plik zawiera wszystkie
JENGA = "Klocek Jenga"
NO_PHYSICS = "Fizyka klocków wymaga PyBullet. Uruchom FIZYKA.cmd lub zainstaluj requirements-physics.txt."


def table(*heads):
    t = QTableWidget(0, len(heads))
    t.setHorizontalHeaderLabels(heads)
    t.verticalHeader().hide()
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def fill(t, rows):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for k, value in enumerate(row):
            t.setItem(i, k, QTableWidgetItem(str(value)))


class Panel(QWidget):
    """Sesja debuggera powstaje przy pierwszym poleceniu i znika po zmianie programu lub danych."""

    def __init__(self, editor):
        super().__init__()
        self.setObjectName("panel")
        self.editor, self.w = editor, editor.w
        self.session, self.key = None, None
        self.breaks = set()
        self.variables = table("Miejsce", "Nazwa", "Wartość")
        self.trace = table("Nr", "Blok", "Instrukcja", "Start [s]", "Uwaga")
        self.trace.itemClicked.connect(self.reveal)
        box = QVBoxLayout(self)
        grid = QGridLayout()
        box.addLayout(grid)
        self.buttons = {}
        for i, (name, title, tip, keys, fn) in enumerate((
            ("step", "Krok", "Jeden blok, także wewnątrz podprogramu (F10)", "F10", lambda: self.go("step")),
            ("over", "Przejdź", "Cały podprogram jednym krokiem (Shift+F10)", "Shift+F10", lambda: self.go("over")),
            ("out", "Wyjdź", "Do końca bieżącego podprogramu (Shift+F5)", "Shift+F5", lambda: self.go("out")),
            ("run", "Do punktu", "Do punktu przerwania lub końca programu (F5)", "F5", lambda: self.go("run")),
            ("stop", "Przerwanie", "Włącza lub usuwa punkt przerwania (F9)", "F9", self.toggle),
            ("reset", "Od początku", "Kończy próbę i wraca do pierwszego bloku", None, self.restart),
        )):  # fmt: skip
            b = self.buttons[name] = QPushButton(title)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, f=fn: f())
            grid.addWidget(b, i // 2, i % 2)
            if keys:
                QShortcut(QKeySequence(keys), editor, fn)
        form = QFormLayout()
        box.addLayout(form)
        self.physics = QCheckBox("Fizyka klocków")
        self.physics.setToolTip("Klocki Jenga ze sceny można chwytać. @klocek pochodzi wtedy z kontaktu szczęk.")
        self.noise = QDoubleSpinBox()
        self.noise.setRange(0, 200)
        self.noise.setDecimals(1)
        self.seed = QSpinBox()
        self.seed.setRange(0, 999999)
        form.addRow(self.physics)
        form.addRow("Szum nacisku [ADC]", self.noise)
        form.addRow("Ziarno", self.seed)
        self.physics.toggled.connect(lambda _: self.sync())
        self.noise.valueChanged.connect(lambda _: self.sync())
        self.seed.valueChanged.connect(lambda _: self.sync())
        self.points = QListWidget()
        self.points.setMinimumHeight(60)
        self.points.setAccessibleName("Punkty kontrolne")
        self.points.itemDoubleClicked.connect(lambda _: self.recall())
        box.addWidget(self.points, 1)
        grid = QGridLayout()
        box.addLayout(grid)
        for i, (title, fn) in enumerate((
            ("Zapisz stan…", self.keep), ("Przywróć stan", self.recall), ("Usuń stan", self.forget),
        )):  # fmt: skip
            b = QPushButton(title)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            grid.addWidget(b, i // 2, i % 2)
        files = QPushButton("Przebieg")
        files.setAutoDefault(False)
        self.files = QMenu(files)
        for title, fn in (
            ("Zapisz ślad JSONL…", self.save_jsonl),
            ("Zapisz ślad CSV…", self.save_csv),
            ("Porównaj z plikiem…", self.pick_compare),
            ("Powtórz przebieg z pliku…", self.pick_replay),
        ):
            self.files.addAction(title, fn)
        files.setMenu(self.files)
        grid.addWidget(files, 1, 1)
        self.show_state()

    # Sesja

    def signature(self):
        """Zmiana czegokolwiek z tej listy kończy próbę. Położenie bloków na diagramie nie ma znaczenia."""
        program = to_data(self.editor.flow.program)
        for f in program["functions"]:
            for b in f["blocks"]:
                del b["x"], b["y"]
        objects = [record(o) for o in self.w.objects] if self.physics.isChecked() else None
        rest = [self.editor.flow.sensors.tracks, self.w.console.clips, self.noise.value(), self.seed.value(), objects]
        return json.dumps([program, rest]), self.w.cfg

    def sync(self):
        """Po zmianie danych porzuca nieaktualną próbę."""
        if self.session is not None and self.signature() != self.key:
            self.reset()
            self.editor.status.setText("Zmieniono program lub dane. Próba zacznie się od początku.")
        functions = self.editor.flow.program.functions
        self.breaks = {(f, b) for f, b in self.breaks if f in functions and b in functions[f].blocks}
        if self.session is not None:
            self.session.breaks = self.breaks
        self.mark()

    def reset(self):
        if self.session is not None:
            self.session.close()
        self.session = self.key = None
        self.show_state()

    def restart(self):
        self.editor.halt()
        start = self.session.setup.start if self.session is not None else None
        self.reset()
        if start is not None:
            self.w.pose(list(start))
        self.mark()
        self.editor.status.setText("Próba zacznie się od bloku Start")

    def begin(self):
        """Tworzy próbę z bieżącej pozycji ramienia albo wraca do przerwanej."""
        self.w.stop()
        if not self.editor.commit():
            return False
        self.sync()
        if self.session is None:
            self.w.tooling.check()
            objects = [record(o) for o in self.w.objects if o.kind == JENGA] if self.physics.isChecked() else None
            setup = prepare(
                self.editor.flow.program, self.w.q, self.w.cfg, self.w.console.clips, self.editor.flow.sensors,
                {"nacisk": self.noise.value()}, self.seed.value(), objects,
            )  # fmt: skip
            self.key = self.signature()
            self.session = Debugger(setup, self.w.cfg)
            self.session.breaks = self.breaks
        elif self.w.q != self.session.machine.q:
            self.w.pose(list(self.session.machine.q))  # ruch przerwany klawiszem Esc albo suwaki
        return True

    def guard(self, fn):
        """Błąd programu, danych lub biblioteki trafia do paska stanu."""
        try:
            return fn()
        except ImportError:
            self.editor.status.setText(NO_PHYSICS)
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            self.editor.status.setText(str(exc))
            if getattr(exc, "function", None):
                self.editor.go_to(exc.function, exc.block)
        return None

    # Polecenia

    def go(self, mode):
        self.guard(lambda: self.advance(mode))

    def advance(self, mode):
        if not self.begin():
            return
        d = self.session
        before = d.capture()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            result = d.go(mode)
        finally:
            QApplication.restoreOverrideCursor()
        note = f"Przed blokiem {d.next[1]} • {result.reason}" if d.next and result.error is None else result.reason
        if result.frames:
            objects = [o for o in self.w.objects if o.kind != JENGA] if d.world else None
            spans = [(e.step.function, e.step.block, e.step.frames) for e in result.entries]
            if not self.w.play(result.frames, self.editor.follow(spans, self.arrive), objects=objects):
                # Kontrola trasy odrzuciła ruch, więc próba wraca przed to polecenie.
                d.recall(before)
                note = "Ruch zatrzymany przez kontrolę trasy. Sprawdź komunikat Studio."
            self.editor.activateWindow()
        d.discard(before)
        self.show_state()
        if not self.w.timer.isActive():
            self.arrive()
        self.editor.status.setText(str(result.error) if result.error else f"{note} • {d.machine.now:.2f} s")
        if result.error is None and result.reason not in (END, BREAK, FAILED):
            return
        self.editor.bottom.setCurrentWidget(self.trace if d.next is None else self.variables)

    def arrive(self):
        """Pauza: pokazuje blok, który wykona się jako następny."""
        if self.session is not None and self.session.next is not None:
            function, _ = self.session.next
            if function != self.editor.name:
                self.editor.select_function(function)
        self.mark()

    def mark(self):
        d = self.session
        self.editor.diagram.mark(d.next if d is not None else None, self.breaks, self.editor.name)

    def toggle(self):
        keys = {(self.editor.name, k) for k in self.editor.selected()}
        if not keys:
            return self.editor.status.setText("Zaznacz blok, przed którym program ma się zatrzymać")
        self.breaks ^= keys
        if self.session is not None:
            self.session.breaks = self.breaks
        self.mark()

    # Punkty kontrolne

    def keep(self):
        def save():
            if not self.begin():
                return
            name, ok = QInputDialog.getText(
                self, "Zapisz stan", "Nazwa", text=f"Instrukcja {len(self.session.trace) + 1}"
            )
            if ok:
                self.session.save(name)
                self.show_state()

        self.guard(save)

    def chosen(self):
        item = self.points.currentItem()
        return item.data(Qt.UserRole) if item and self.session is not None else None

    def recall(self):
        name = self.chosen()
        if name is None:
            return
        self.w.stop()
        self.session.restore(name)
        self.w.pose(list(self.session.machine.q))
        self.show_state()
        self.arrive()
        self.editor.status.setText(f"Przywrócono „{name}”")

    def forget(self):
        if (name := self.chosen()) is not None:
            self.session.drop(name)
            self.show_state()

    # Podgląd

    def show_state(self):
        d, chosen = self.session, self.chosen()
        self.points.clear()
        if d is None:
            fill(self.variables, [])
            fill(self.trace, [])
            return
        for name, point in d.points.items():
            self.points.addItem(f"{name}   •   {point.count} instr.")
            self.points.item(self.points.count() - 1).setData(Qt.UserRole, name)
            if name == chosen:
                self.points.setCurrentRow(self.points.count() - 1)
        rows = [("następny blok", label if label == "Wynik" else f"{label}: {text}", v) for label, text, v in d.preview()]
        fill(self.variables, rows + d.variables() + describe(d.places()))
        fill(self.trace, [
            (e.step.index + 1, f"{e.step.function} {e.step.block}", e.step.op, f"{e.step.start_s:.2f}", e.step.note)
            for e in d.trace[-SHOWN:]
        ])  # fmt: skip
        self.trace.scrollToBottom()

    def reveal(self, item):
        first = max(0, len(self.session.trace) - SHOWN)
        step = self.session.trace[first + item.row()].step
        self.editor.go_to(step.function, step.block)

    # Pliki

    def reason(self):
        d = self.session
        return str(d.error) if d.error else END if d.next is None else "przerwano"

    def ready(self):
        if self.session is None or not self.session.trace:
            self.editor.status.setText("Najpierw wykonaj choć jeden krok")
            return False
        return True

    def save_jsonl(self):
        if self.ready():
            self.store("przebieg.jsonl", "Przebieg (*.jsonl)",
                       lambda: write_jsonl(self.session.setup, self.session.trace, self.reason()).encode())  # fmt: skip

    def save_csv(self):
        if self.ready():
            self.store("przebieg.csv", "CSV (*.csv)", lambda: write_csv(self.session.trace))

    def store(self, name, kind, data):
        path = QFileDialog.getSaveFileName(self, "Ślad programu", name, kind)[0]
        if path:
            suffix = Path(name).suffix
            path = path if path.lower().endswith(suffix) else path + suffix
            if self.guard(lambda: write(path, [data()]) or True):
                self.editor.status.setText(f"Zapisano {Path(path).name} • {len(self.session.trace)} instrukcji")

    def pick(self):
        path = QFileDialog.getOpenFileName(self, "Przebieg", "", "Przebieg (*.jsonl)")[0]
        return self.guard(lambda: read_jsonl(Path(path).read_text(encoding="utf-8"))) if path else None

    def pick_compare(self):
        if self.ready() and (found := self.pick()):
            self.tell(compare(self.session.trace, found[1]), len(found[1]), "Ślad zgodny z plikiem")

    def pick_replay(self):
        if found := self.pick():
            setup, expected, _ = found
            result = self.guard(lambda: replay(setup, self.w.cfg))
            if result:
                # Zapis przerwanej próby porównuje się do miejsca przerwania.
                self.tell(compare(result[0][: len(expected)], expected), len(expected), "Powtórzony przebieg zgodny z plikiem")

    def tell(self, difference, count, text):
        self.editor.status.setText(f"Pierwsza różnica • {difference}" if difference else f"{text} • {count} instrukcji")

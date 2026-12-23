"""Porównanie rozwiązań IK dla jednego celu. Nic nie jest wysyłane do ramienia."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from host.simulation.scene import geometry
from host.simulation.wires import SLACK

from .checker import CollisionChecker
from .ranking import GOOD_MM, Ranking, orient, rank
from .screens import Dialog
from .tasks import Worker

COLUMNS = ["Pochylenie °", "Obrót °", "Odstęp mm", "Zapas osi", "Najsłabszy kierunek", "Koszt"]
SHOWN = 12


class Solutions(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.worker = None
        self.choices = []
        self.setWindowTitle("Studio   /   Rozwiązania IK")
        self.resize(820, 620)
        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)
        line = QHBoxLayout()
        tip = geometry(w.q, w.cfg)[0][-1]
        self.xyz = [self.spin(line, v, -800, 800, axis + "  ") for axis, v in zip("XYZ", tip)]
        form.addRow("Cel TCP [mm]", line)
        line = QHBoxLayout()
        self.pitch = self.spin(line, -90, -90, 90, "", "°")
        self.lean = self.spin(line, 15, 0, 90, "± ", "°")
        form.addRow("Pochylenie", line)
        line = QHBoxLayout()
        self.roll = self.spin(line, w.q[4], 0, 180, "", "°")
        self.turn = self.spin(line, 0, 0, 90, "± ", "°")
        form.addRow("Obrót osi 5", line)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemSelectionChanged.connect(self.describe)
        root.addWidget(self.table, 1)
        self.text = QLabel(
            f"Koszt łączy odstęp do {GOOD_MM:.0f} mm, zapas do limitów osi, trudność ruchu i drogę od bieżącej pozycji."
        )
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignTop)
        self.text.setMinimumHeight(64)
        root.addWidget(self.text)
        row = QHBoxLayout()
        root.addLayout(row)
        self.go = self.button(row, "Oblicz", self.launch)
        self.go.setObjectName("primary")
        self.show_pose = self.button(row, "Pokaż w widoku", self.use)
        self.show_pose.setEnabled(False)
        self.button(row, "Zamknij", self.reject)

    def spin(self, line, value, low, high, prefix="", suffix=""):
        field = QDoubleSpinBox()
        field.setRange(low, high)
        field.setDecimals(1)
        field.setValue(value)
        field.setPrefix(prefix)
        field.setSuffix(suffix)
        line.addWidget(field)
        return field

    def button(self, row, title, fn):
        b = QPushButton(title)
        b.clicked.connect(lambda _=False: fn())
        row.addWidget(b)
        return b

    @property
    def selected(self):
        row = self.table.currentRow()
        return self.choices[row] if 0 <= row < len(self.choices) else None

    def launch(self):
        cfg, objects, start = self.w.cfg, list(self.w.objects), list(self.w.q)
        xyz = [f.value() for f in self.xyz]
        goal = dict(
            pitch=self.pitch.value(),
            roll=self.roll.value(),
            pitch_tolerance=self.lean.value(),
            roll_tolerance=self.turn.value(),
        )

        def compute(cancel):
            checker = CollisionChecker(cfg, [o.box for o in objects], cancelled=cancel, slack=SLACK)
            ranking = Ranking(checker, start, grip=start[5])
            found = rank(ranking, xyz, **goal)
            best = orient(ranking, xyz, **goal)
            return [best, *(c for c in found if c.cost > best.cost)][:SHOWN]

        self.choices = []
        self.table.setRowCount(0)
        self.go.setEnabled(False)
        self.show_pose.setEnabled(False)
        self.text.setText("Obliczanie…")
        self.worker = Worker(compute)
        self.worker.finished.connect(self.ready)
        self.worker.start()

    def ready(self):
        job, self.worker = self.worker, None
        if job is None:
            return
        job.deleteLater()
        self.go.setEnabled(True)
        if job.result is None:
            self.text.setText(job.error)
            return
        self.choices = job.result
        self.table.setRowCount(len(self.choices))
        for i, c in enumerate(self.choices):
            cells = (
                f"{c.pitch:.1f}",
                f"{c.roll:.1f}",
                f"{c.clearance:.1f}",
                f"{100 * min(c.margins):.0f}% • oś {c.tightest}",
                f"{c.mobility.worst:.2f} mm/°",
                f"{c.cost:.3f}",
            )
            for j, text in enumerate(cells):
                self.table.setItem(i, j, QTableWidgetItem(text))
        self.table.selectRow(0)

    def describe(self):
        c = self.selected
        self.show_pose.setEnabled(c is not None)
        if c is None:
            return
        angles = "   ".join(f"{i}: {v:.1f}°" for i, v in enumerate(c.q, 1))
        note = f"{c.mobility.state.capitalize()} • {c.mobility.reason}" if c.mobility.reason else "Bez osobliwości"
        self.text.setText(f"Osie   {angles}\n{note}")

    def use(self):
        if self.selected:
            self.w.change(self.w.q, list(self.selected.q))
            self.accept()

    def done(self, code):
        if self.worker:
            self.worker.shutdown()
            self.worker = None
        super().done(code)


def launch_ik(w):
    w.console.halt()
    dialog = Solutions(w)
    dialog.exec()
    dialog.deleteLater()

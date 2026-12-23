"""Read-only static analysis of a frozen Studio scene."""

from dataclasses import asdict
import json
import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .balance import AXES, Settings, analyze, capacity, grid, levels
from .projects import atomic
from .screens import Dialog
from .tasks import Worker

COLORS = {
    "IK": "#53647a",
    "kolizja": "#b07aff",
    "moment": "#f5ac42",
    "podparcie": "#ee5363",
    "w zakresie": "#26b59a",
}


def summary(row):
    if "percent" not in row:
        title = "Brak rozwiązania kinematyki" if row["state"] == "IK" else "Kolizja lub ograniczenie osi"
        return title + (f"\n{row['reason']}" if row.get("reason") else "")
    limits = row["interval_g"]
    span = (
        "brak"
        if limits is None
        else f"{limits[0]:.1f} – " + ("∞" if limits[1] is None else f"{limits[1]:.1f}") + " g"
    )

    def xyz(field):
        return " / ".join(f"{v:.1f}" for v in row[field])

    lines = [f"TCP XYZ   {xyz('tcp_mm')} mm   •   {row['state']}"]
    for axis, t, r in zip(AXES, row["torque_kgf_cm"], row["percent"]):
        lines.append(f"{axis}   {t:+.2f} kgf·cm   •   {r:.1f}%")
    lines.extend(
        [
            f"Największe wykorzystanie   {row['limiting']}",
            f"Zakres statyczny   {span}",
            f"Masa układu   {row['mass_g'] / 1000:.3f} kg",
            f"Środek XYZ   {xyz('center_mm')} mm",
            f"Krawędź   {row['edge']}   •   {row['margin_mm']:.1f} mm",
            f"Moment przy krawędzi   {row['restoring_nm']:.2f} N·m",
        ]
    )
    return "\n".join(lines)


# Górna granica przedziału [g] i kolor. Jeden odcień, ciemniejszy oznacza większy limit.
SCALE = [(50, "#cfe3ff"), (100, "#a4c8fb"), (200, "#74a8f2"), (400, "#4684de"), (math.inf, "#1f5fbd")]


def shade(row):
    """Kolor limitu ładunku. Pola bez rozwiązania mają kolor stanu."""
    if "percent" not in row:
        return COLORS[row["state"]]
    limit = capacity(row)
    return "#7a3640" if limit <= 0 else next(color for top, color in SCALE if limit <= top)


def ranges():
    """Podpisy przedziałów skali."""
    low, result = 0, []
    for top, color in SCALE:
        result.append((f"{low}–{top:g} g" if top < math.inf else f"ponad {low} g", color))
        low = top
    return [*result, ("bez zapasu", "#7a3640"), *((k, COLORS[k]) for k in ("IK", "kolizja"))]


def key_text(items):
    return "   ".join(f'<span style="color:{color}">■</span> {name}' for name, color in items)


class Balance(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Statyka R2 • symulacja offline")
        self.resize(1060, 620)
        self.cfg, self.q, self.objects = w.cfg, list(w.q), list(w.objects)
        self.worker = None
        root = QVBoxLayout(self)
        root.addWidget(
            QLabel(
                "Progi przykładowe • bez dynamiki, siły chwytu i weryfikacji trasy. Obrót podstawy i skręt chwytaka poza oceną."
            )
        )
        layout = QHBoxLayout()
        root.addLayout(layout)
        left = QVBoxLayout()
        layout.addLayout(left)
        form = QFormLayout()
        left.addLayout(form)
        self.fields = []
        s = Settings()
        for label, value, low, high in [
            ("Ładunek [g]", s.payload, 0, 5000),
            ("Płyta [g]", s.plate, 1, 50000),
            ("Stała podstawa [g]", s.base, 0, 5000),
            *((f"{a} [kgf·cm]", v, 0.1, 100) for a, v in zip(AXES, s.limits)),
            ("Z mapy [mm]", s.z, 0, 350),
            ("Cofnięcie podpór [mm]", 0, 0, 220),
        ]:
            field = QDoubleSpinBox()
            field.setRange(low, high)
            field.setValue(value)
            field.valueChanged.connect(self.reset)
            form.addRow(label, field)
            self.fields.append(field)
        self.text = QLabel()
        left.addWidget(self.text)
        self.current = QPushButton("Bieżąca pozycja")
        self.current.clicked.connect(self.pose)
        left.addWidget(self.current)
        self.run = QPushButton("Oblicz mapę")
        self.run.clicked.connect(self.compute)
        left.addWidget(self.run)
        self.save = QPushButton("Eksport JSON")
        self.save.clicked.connect(self.export)
        left.addWidget(self.save)
        right = QVBoxLayout()
        layout.addLayout(right, 1)
        self.view = QComboBox()
        self.view.addItems(["Stan układu", "Szacowany limit ładunku z modelu"])
        self.view.currentIndexChanged.connect(self.paint)
        right.addWidget(self.view)
        right.addWidget(QLabel("Pionowy chwyt 25 mm   •   X od dołu, Y od prawej [mm]   •   kliknij pole"))
        self.table = QTableWidget(15, 29)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalHeaderLabels([str(y) if y % 100 == 0 else "" for y in range(350, -351, -25)])
        self.table.setVerticalHeaderLabels([str(x) for x in range(350, -1, -25)])
        for header in (self.table.horizontalHeader(), self.table.verticalHeader()):
            header.setMinimumSectionSize(12)
            header.setSectionResizeMode(QHeaderView.Stretch)
        horizontal = self.table.horizontalHeader()
        horizontal.setStyleSheet("QHeaderView::section {padding: 0px; font-size: 11px;}")
        horizontal.setMinimumSectionSize(20)
        horizontal.setTextElideMode(Qt.ElideNone)
        self.table.verticalHeader().setMinimumWidth(44)
        self.table.cellClicked.connect(self.inspect)
        right.addWidget(self.table)
        self.key = QLabel()
        right.addWidget(self.key)
        self.status = QLabel()
        right.addWidget(self.status)
        self.reset()

    def reset(self):
        v = [f.value() for f in self.fields]
        self.settings = Settings(*v[:3], tuple(v[3:6]), *v[6:])
        self.rows = []
        self.table.clearContents()
        self.status.setText("Mapa nieobliczona")
        self.result = analyze(self.cfg, self.q, self.settings)
        self.pose()

    def pose(self):
        self.text.setText("Bieżąca pozycja • bez testu kolizji\n" + summary(self.result))

    def compute(self):
        if self.worker:
            self.worker.requestInterruption()
            return
        self.reset()
        for field in self.fields:
            field.setEnabled(False)
        self.save.setEnabled(False)
        self.run.setText("Anuluj")
        self.status.setText("Obliczanie 435 punktów…")
        self.worker = Worker(lambda cancel: list(grid(self.cfg, self.objects, self.settings, cancel)))
        self.worker.finished.connect(self.ready)
        self.worker.start()

    def ready(self):
        job, self.worker = self.worker, None
        if not job:
            return
        job.deleteLater()
        for field in self.fields:
            field.setEnabled(True)
        self.save.setEnabled(True)
        self.run.setText("Oblicz mapę")
        if job.result is None or job.isInterruptionRequested():
            self.status.setText(job.error or "Anulowano")
            return
        self.rows = job.result
        self.paint()

    def paint(self):
        limits = self.view.currentIndex() == 1
        self.key.setText(key_text(ranges() if limits else COLORS.items()))
        if not self.rows:
            return
        for row in self.rows:
            item = QTableWidgetItem()
            item.setBackground(QColor(shade(row) if limits else COLORS[row["state"]]))
            item.setToolTip(f"X {row['x']}   Y {row['y']}\n" + summary(row))
            self.table.setItem(14 - row["x"] // 25, 14 - row["y"] // 25, item)
        if limits:
            found = levels(self.rows)
            self.status.setText(
                f"Mediana {found['median']:.0f} g   •   5–95%: {found['p5']:.0f}–{found['p95']:.0f} g   •   "
                "model dla podanych progów, nie udźwig dopuszczalny"
                if found
                else "Żadne pole nie mieści się w progach"
            )
            return
        count = sum(r["state"] == "w zakresie" for r in self.rows)
        self.status.setText(f"W zakresie progów   {count} / {len(self.rows)} próbek")

    def inspect(self, i, j):
        if self.rows:
            row = self.rows[(14 - i) * 29 + 28 - j]
            self.text.setText(f"Mapa   X {row['x']}   Y {row['y']} mm\n" + summary(row))

    def export(self):
        path = QFileDialog.getSaveFileName(self, "Statyka", "statyka.json", "JSON (*.json)")[0]
        if path:
            try:
                atomic(
                    path,
                    json.dumps(
                        dict(
                            settings=asdict(self.settings),
                            angles=self.q,
                            current=self.result,
                            grid=self.rows,
                            limit=levels(self.rows),
                            note="Szacunek modelowy dla podanych progów, nie udźwig dopuszczalny",
                        ),
                        ensure_ascii=False,
                        allow_nan=False,
                        indent=2,
                    ),
                )
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Statyka", str(exc))

    def done(self, code):
        if self.worker:
            self.worker.shutdown()
            self.worker = None
        super().done(code)


def launch_balance(w):
    w.console.halt()
    dialog = Balance(w)
    dialog.exec()
    dialog.deleteLater()

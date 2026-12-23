"""Isolated commissioning dialog. Projects and simulated poses never become commands."""

from datetime import datetime
import json
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from host.config import DEFAULT_CONFIG_PATH
from host.config.calibration import export
from host.config.tools import require
from host.serial_link import find_arduino_port
from host.serial_link.protocol import Feature

from .projects import atomic
from .screens import Dialog
from .service import Session

CHECKS = [
    "Sprawdzono okablowanie, polaryzację i mocowania przy odłączonym zasilaniu.",
    "Sprawdzono niezależny wyłącznik zasilania napędów.",
    "Sprawdzono READY, STOP i odczyt POS bez zasilania napędów.",
    "Zweryfikowano kierunki i zakresy wszystkich osi na stanowisku.",
    "Sprawdzono odczyt FSR i reakcję chwytaka.",
    "Sprawdzono utratę USB i brak samoczynnego wznowienia.",
    "Zapisano wyniki pomiarów prądu, temperatury i luzów.",
]


def button(label, fn):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(fn)
    return b


class Bench(Dialog):
    def __init__(self, w):
        super().__init__(w)
        self.cfg = w.cfg
        self.setWindowTitle("Sprzęt • stanowisko serwisowe")
        self.resize(790, 600)
        root = QVBoxLayout(self)
        warning = QLabel(
            "Otwarcie USB może zresetować Uno. Serwa tracą wtedy impulsy i ramię może opaść, a ze starszym firmware od razu ruszają. Pierwszy krok włącza impulsy tylko wybranej osi. STOP programowy utrzymuje PWM. Użyj niezależnego wyłącznika zasilania napędów."
        )
        warning.setWordWrap(True)
        root.addWidget(warning)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        self.session = Session(self.cfg, self.record)
        row = QHBoxLayout()
        root.addLayout(row)
        self.ports = QComboBox()
        self.scan = button("Odśwież", self.refresh)
        self.connect_btn = button("Połącz", self.connect_port)
        self.disconnect = button("Rozłącz", self.close_port)
        row.addWidget(self.ports, 1)
        for b in (self.scan, self.connect_btn, self.disconnect):
            row.addWidget(b)
        self.state = QLabel()
        self.state.setWordWrap(True)
        root.addWidget(self.state)
        self.stop_btn = button("STOP PROGRAMOWY   •   Esc", self.stop)
        self.stop_btn.setStyleSheet("background:#a32531;color:white;font-weight:bold;padding:10px")
        root.addWidget(self.stop_btn)
        self.pinned = [self.stop_btn]
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        panel = QWidget()
        self.tabs.addTab(panel, "Sterownik")
        grid = QGridLayout(panel)
        for i, title in enumerate(["Oś", "Zakres °", "Cel °", "Zadane Uno °", "Różnica °", "Zmierzone °"]):
            grid.addWidget(QLabel(title), 0, i)
        self.cells = []
        for i, j in enumerate(self.cfg.joints, 1):
            grid.addWidget(QLabel(f"{i}. {j.name}"), i, 0)
            grid.addWidget(QLabel(f"{j.min_deg:g} – {j.max_deg:g}"), i, 1)
            cells = [QLabel("—") for _ in range(4)]
            self.cells.append(cells)
            for k, cell in enumerate(cells, 2):
                grid.addWidget(cell, i, k)
        grid.addWidget(QLabel("Zadane Uno to kąty obliczone, przed pierwszym krokiem osi bez impulsów. Zmierzone wymagają czujnika na wale."), 7, 0, 1, 6)
        self.allow = QCheckBox("Stanowisko zabezpieczone • zezwól na jeden krok")
        self.allow.toggled.connect(self.update_state)
        grid.addWidget(self.allow, 8, 0, 1, 5)
        self.axis = QComboBox()
        self.axis.addItems([j.name for j in self.cfg.joints])
        self.axis.currentIndexChanged.connect(lambda: self.allow.setChecked(False))
        self.minus = button("−1°", lambda: self.step(-1))
        self.plus = button("+1°", lambda: self.step(1))
        grid.addWidget(self.axis, 9, 0, 1, 2)
        grid.addWidget(self.minus, 9, 2)
        grid.addWidget(self.plus, 9, 3)
        self.tabs.addTab(self.log, "Monitor USB")
        self.setup_calibration()
        self.setup_report()
        self.tabs.currentChanged.connect(lambda: self.allow.setChecked(False))
        self.timer = QTimer(self, interval=20)
        self.timer.timeout.connect(self.poll)
        self.refresh()
        self.timer.start()

    def setup_calibration(self):
        page = QWidget()
        self.tabs.addTab(page, "Kalibracja")
        form = QFormLayout(page)
        self.channel = QComboBox()
        self.channel.addItems([f"{i + 1}/6 • {j.name}" for i, j in enumerate(self.cfg.joints)])
        form.addRow("Etap", self.channel)
        self.fields = []
        for title, lo, hi in [
            ("Spoczynek [°]", 0, 180),
            ("Minimum [µs]", 300, 3000),
            ("Maksimum [µs]", 300, 3000),
        ]:
            control = QSpinBox()
            control.setRange(lo, hi)
            self.fields.append(control)
            form.addRow(title, control)
        fw = self.cfg.firmware
        self.axes = [list(row) for row in zip(self.cfg.rest_angles, fw.pulse_min_us, fw.pulse_max_us)]
        self.current = 0
        self.channel.currentIndexChanged.connect(self.change_axis)
        self.show_axis()
        form.addRow(button("Następna oś", lambda: self.channel.setCurrentIndex((self.current + 1) % 6)))
        note = QLabel(
            "Wprowadź zmierzone wartości. Eksport tworzy nowy katalog z config.yaml i config.h. Nie zmienia aktywnej konfiguracji ani Arduino."
        )
        note.setWordWrap(True)
        form.addRow(note)
        form.addRow(button("Eksportuj propozycję kalibracji", self.save_calibration))

    def show_axis(self):
        j = self.cfg.joints[self.current]
        self.fields[0].setRange(int(j.min_deg), int(j.max_deg))
        for field, value in zip(self.fields, self.axes[self.current]):
            field.setValue(int(value))

    def change_axis(self, index):
        self.axes[self.current] = [v.value() for v in self.fields]
        self.current = index
        self.show_axis()

    def save_calibration(self):
        folder = QFileDialog.getExistingDirectory(self, "Katalog nadrzędny")
        if folder:
            self.change_axis(self.current)
            path = Path(folder) / datetime.now().strftime("kalibracja-%Y%m%d-%H%M%S")
            try:
                export(DEFAULT_CONFIG_PATH, path, 0, axes=self.axes)
            except (OSError, ValueError, TypeError) as exc:
                QMessageBox.warning(self, "Kalibracja", str(exc))
                return
            QMessageBox.information(self, "Zapisano", str(path))

    def setup_report(self):
        page = QWidget()
        self.tabs.addTab(page, "Odbiór")
        layout = QVBoxLayout(page)
        self.checks = [QCheckBox(s) for s in CHECKS]
        for c in self.checks:
            layout.addWidget(c)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Operator, numer stanowiska, wyniki pomiarów i uwagi")
        layout.addWidget(self.notes)
        layout.addWidget(button("Zapisz raport i końcówkę dziennika", self.save_report))

    def report(self):
        return dict(
            czas=datetime.now().astimezone().isoformat(),
            port=self.ports.currentData(),
            stan=self.session.state,
            firmware=self.firmware(),
            pozycja=self.position(),
            uwagi=self.notes.toPlainText(),
            deklaracje={c.text(): c.isChecked() for c in self.checks},
            dziennik=self.log.toPlainText().splitlines(),
        )

    def firmware(self):
        fw = self.session.firmware
        return fw and dict(protokol=fw.version, funkcje=[f.name for f in Feature if f in fw.features])

    def position(self):
        status = self.session.status
        return status and dict(zadane_deg=list(status.commanded), zmierzone_deg=status.measured)

    def save_report(self):
        path = QFileDialog.getSaveFileName(self, "Raport", "odbior.json", "JSON (*.json)")[0]
        if path:
            try:
                atomic(path, json.dumps(self.report(), ensure_ascii=False, indent=2))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Raport", str(exc))

    def record(self, line):
        self.log.appendPlainText(datetime.now().strftime("%H:%M:%S.%f")[:-3] + "  " + line)

    def refresh(self):
        from serial.tools import list_ports

        self.ports.clear()
        try:
            ports = list(list_ports.comports())
            suggested = find_arduino_port(lambda: ports)
            for p in ports:
                self.ports.addItem(f"{p.device} • {p.description}", p.device)
            if suggested:
                self.ports.setCurrentIndex(self.ports.findData(suggested))
        except OSError as exc:
            self.record(str(exc))
        self.update_state()

    def connect_port(self):
        device = self.ports.currentData()
        if (
            QMessageBox.question(
                self,
                "Połączenie USB",
                f"Otworzyć {device}? Ramię może opaść lub wykonać ruch startowy. Podeprzyj je i potwierdź zabezpieczenie stanowiska.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.invoke(lambda: self.session.open(device))

    def invoke(self, fn):
        self.allow.setChecked(False)
        try:
            fn()
        except (OSError, ValueError) as exc:
            self.session.close(str(exc))
        self.update_state()

    def step(self, sign):
        if self.allow.isChecked():
            self.invoke(lambda: self.session.jog(self.axis.currentIndex(), sign))

    def stop(self):
        self.invoke(self.session.stop)

    def close_port(self):
        self.invoke(self.session.close)

    def poll(self):
        if self.session.port is not None:
            self.session.tick()
            self.update_state()

    def update_state(self):
        s = self.session
        connected = s.port is not None
        self.scan.setEnabled(not connected)
        self.ports.setEnabled(not connected)
        self.connect_btn.setEnabled(not connected and self.ports.count() > 0)
        self.disconnect.setEnabled(connected)
        self.stop_btn.setEnabled(connected)
        if not s.available:
            self.allow.setChecked(False)
        self.allow.setEnabled(s.available)
        self.minus.setEnabled(s.available and self.allow.isChecked())
        self.plus.setEnabled(self.minus.isEnabled())
        fsr = str(s.status.fsr) if s.status else "—"
        self.state.setText(f"{s.state}   •   FSR {fsr}   •   {s.firmware or 'firmware nieznany'}   {s.error}")
        for i, (goal, pos, diff, measured) in enumerate(self.cells):
            goal.setText(str(s.goal[i]) if s.goal else "—")
            pos.setText(str(s.status.commanded[i]) if s.status else "—")
            diff.setText(str(s.status.commanded[i] - s.goal[i]) if s.goal and s.status else "—")
            shaft = s.status.measured if s.status else None
            measured.setText(f"{shaft[i]:.1f}" if shaft else "—")

    def reject(self):
        if self.session.port is not None:
            self.stop()
            return
        super().reject()

    def closeEvent(self, event):
        self.close_port()
        super().closeEvent(event)

    def done(self, code):
        self.timer.stop()
        self.close_port()
        super().done(code)


def launch(w):
    require(w.cfg.tool, "stanowisko")
    w.console.halt()
    dialog = Bench(w)
    try:
        dialog.exec()
    finally:
        dialog.close_port()
        dialog.deleteLater()

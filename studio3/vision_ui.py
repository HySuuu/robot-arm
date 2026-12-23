"""Okno wizji. Stan i logika są w session.py, tu jest tylko widok i pytania do użytkownika."""

import json
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from host.simulation.tower import layer_limit
from host.stand import TOWER

from .alignment import describe
from .base_ui import BaseSheet
from .board import Board
from .codes import Code
from .faults import Fault, message
from .fields_ui import FieldEditor
from .messages import text
from .projects import atomic
from .screens import Dialog
from .session import VisionSession
from .vision import Held, playback


class Shared:
    """Pole lub metoda sesji dostępna także jako atrybut okna."""

    def __init__(self, name):
        self.name = name

    def __get__(self, window, owner=None):
        return self if window is None else getattr(window.session, self.name)

    def __set__(self, window, value):
        setattr(window.session, self.name, value)


class Vision(Dialog):
    jobs_ready = Signal()

    def __init__(self, w, session=None):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Robot Arm Studio   /   Widzenie komputerowe")
        self.resize(990, 650)
        self.session = session or VisionSession(w.cfg)
        self.jobs_ready.connect(self.collect, Qt.QueuedConnection)
        self.session.jobs.notify = self.jobs_ready.emit
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.session.tick)
        self.sheet = None
        self.grid = QGridLayout(self)
        self.grid.setColumnStretch(0, 3)
        self.grid.setColumnStretch(1, 2)
        self.grid.setColumnStretch(2, 2)
        self.grid.setRowStretch(6, 1)
        self.board = Board(self)
        self.grid.addWidget(self.board, 0, 0, 11, 1)
        self.actions = []
        self.mode = QComboBox()
        self.mode.addItems(["Kolory i figury", "Klocki Jenga"])
        self.mode.currentIndexChanged.connect(lambda index: self.session.set_mode(index == 1))
        self.grid.addWidget(self.mode, 0, 1, 1, 2)
        self.index = QSpinBox()
        self.index.setRange(0, 20)
        self.index.setPrefix("Kamera   ")
        self.index.setValue(w.cfg.camera.index)
        self.index.valueChanged.connect(self.session.change_device)
        self.grid.addWidget(self.index, 1, 1)
        self.cam_btn = self.button(1, 2, "Włącz kamerę", self.toggle)
        self.button(2, 1, "Otwórz zdjęcie", self.open_image)
        self.button(2, 2, "Demonstracja", self.example)
        self.button(3, 1, "Kalibruj matę", self.reset)
        self.button(3, 2, "Obiektyw • szachownica", self.lens)
        self.button(4, 1, "Wczytaj profil", self.load_profile)
        self.button(4, 2, "Zapisz profil", self.save_profile)
        self.info = QLabel("Mata 240 × 300 mm    /    Wysokość obiektów 15 mm")
        self.info.setWordWrap(True)
        self.info.setMinimumHeight(42)
        self.grid.addWidget(self.info, 5, 1, 1, 2)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Obiekt", "X", "Y", "L × W", "Kąt"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.grid.addWidget(self.table, 6, 1, 1, 2)
        note = QLabel(
            "Współrzędne i wymiary w mm. Żółte punkty wyznaczają kontakt szczęk. Import zastępuje obiekty sceny R2."
        )
        note.setWordWrap(True)
        self.grid.addWidget(note, 7, 1, 1, 2)
        self.scene = self.button(8, 1, "Przenieś do sceny 3D", lambda: self.finish(None))
        self.scene.setObjectName("primary")
        self.sort = self.button(
            8, 2, "Sortuj według koloru", lambda: self.finish("stack" if self.jenga else "color")
        )
        self.shape = self.button(
            9, 1, "Sortuj według kształtu", lambda: self.finish("tower" if self.jenga else "shape")
        )
        self.button(10, 1, "Mapuj 4 kolory", self.map_colors)
        self.board_demo_btn = self.button(10, 2, "Demo platformy", self.platform_demo)
        self.watch = self.button(9, 2, "Obserwuj cel…", self.observe)
        self.height_btn = self.button(11, 1, "Pozycja kamery…", self.height_setup)
        self.recover = self.button(11, 2, "Ponów plan po próbie", self.recovery)
        self.measure_btn = self.button(11, 0, "Zmierz podstawę", self.measure_base)
        self.resume_btn = self.button(12, 1, "Wznów wieżę…", self.resume_tower)
        self.replay_btn = self.button(13, 1, "Odtwórz pomiar…", self.replay_report)
        self.report_btn = self.button(13, 2, "Zapisz pomiar…", self.save_report)
        self.change_btn = self.button(14, 1, "Zapisz zmianę sceny…", self.save_change)
        self.latency_btn = self.button(14, 2, "Zapisz opóźnienia…", self.save_latency)
        self.button(12, 2, "Zamknij", self.reject)
        self.monitor = QLabel()
        self.monitor.setWordWrap(True)
        self.grid.addWidget(self.monitor, 12, 0)
        self.session.notify = self.update_view
        self.enable()

    def update_view(self, event):
        """Pokazuje zmianę zgłoszoną przez sesję."""
        s = self.session
        if event == "info":
            self.info.setText(text(s.info))
        elif event == "monitor":
            self.monitor.setText(text(s.monitor))
        elif event == "picture":
            self.board.paint_frame(s.picture)
        elif event == "frame":
            self.board.painted = s.painted
        elif event == "tracks":
            self.fill_table()
        elif event == "opening":
            self.board.original = None
            self.board.setText("Otwieranie kamery…")
        elif event == "measurement":
            self.show_measurement()
        elif event == "ready":
            self.accept()
        elif event == "failure":
            self.w.motion.collided(s.failure)
        else:
            self.enable()

    def collect(self):
        self.session.pump()

    def fill_table(self):
        self.table.setRowCount(len(self.tracks))
        for row, (idx, obj) in enumerate(self.tracks):
            cells = [
                str(idx),
                f"{obj.color} • {obj.shape}" if hasattr(obj, "color") else "Jenga",
                f"{obj.x:.1f}",
                f"{obj.y:.1f}",
                f"{obj.length:.1f} × {obj.width:.1f}",
                f"{obj.yaw:.1f}°",
            ]
            for col, cell in enumerate(cells):
                self.table.setItem(row, col, QTableWidgetItem(cell))

    def show_measurement(self):
        if self.sheet is not None:
            self.sheet.close()
            self.sheet = None
        if self.measurement is not None:
            self.sheet = BaseSheet(self, self.measurement, self.mat, self.w.dark)
            self.sheet.show()

    def button(self, r, c, label, fn):
        b = QPushButton(label)
        b.clicked.connect(lambda: self.guard(fn))
        self.actions.append(b)
        self.grid.addWidget(b, r, c)
        return b

    def guard(self, fn):
        try:
            fn()
        except (OSError, cv2.error, ValueError, TypeError, KeyError, OverflowError) as exc:
            self.info.setText(text(message(exc)))

    def enable(self):
        can = self.session.allowed
        for b in self.actions[:-1]:
            b.setEnabled(can.idle)
        self.mode.setEnabled(can.idle)
        self.index.setEnabled(can.device)
        self.cam_btn.setText("Zatrzymaj kamerę" if self.camera else "Włącz kamerę")
        if self.camera is None:
            self.timer.stop()
            self.board.painted = None
        self.watch.setEnabled(can.watch)
        self.height_btn.setEnabled(can.idle and self.jenga)
        self.height_btn.setText(
            f"Kamera Z {self.camera_xyz[2]:g} mm…" if self.camera_xyz else "Pozycja kamery…"
        )
        self.recover.setEnabled(can.recover)
        self.resume_btn.setEnabled(can.resume)
        self.measure_btn.setEnabled(can.resume)
        self.replay_btn.setEnabled(can.replay)
        self.report_btn.setEnabled(can.report)
        self.latency_btn.setEnabled(can.idle and bool(self.latency.rows))
        self.change_btn.setEnabled(can.idle and self.scene_change is not None)
        self.scene.setEnabled(can.scene)
        self.sort.setEnabled(can.sort)
        self.shape.setEnabled(can.shape)
        self.shape.setText("Wieża z obrazu" if self.jenga else "Sortuj według kształtu")
        self.board_demo_btn.setText("Demo 9 klocków" if self.jenga else "Demo platformy")
        self.sort.setText("Ułóż stos" if self.jenga else "Sortuj według koloru")

    def toggle(self):
        if self.camera:
            self.stop()
            self.info.setText(text(Code.CAMERA_STOPPED))
            return
        self.session.start_camera()
        self.timer.start()

    def height_setup(self):
        coords = []
        for axis, value in zip("XYZ", self.camera_xyz or (142.5, 0, 800)):
            v, ok = QInputDialog.getDouble(
                self,
                "Środek optyczny • układ robota",
                f"{axis} [mm]" if axis != "Z" else "Z nad płytą [mm] • 0 wyłącza korektę",
                value,
                0 if axis == "Z" else -5000,
                5000,
                1,
            )
            if not ok:
                return
            coords.append(v)
        self.session.set_camera_position(coords)

    def observe(self):
        captured, baseline = list(self.tracks), self.mat
        ids = [str(k) for k, _ in captured]
        if not ids:
            return
        key, ok = QInputDialog.getItem(self, "Obserwacja", "ID obiektu lub szczytu stosu", ids, 0, False)
        if not ok:
            return
        if self.jenga and self.auto_map:
            last = 3 * layer_limit(self.session.cfg)
            number, ok = QInputDialog.getInt(
                self, "Obserwacja Jenga", f"Pole wieży 1–{last} • 0 kończy obserwację", 2, 0, last
            )
            if ok and number:
                self.session.watch_field(captured, baseline, int(key), number)
            elif ok:
                self.session.refresh()
            return
        x, ok = QInputDialog.getInt(self, "Cel", "X [mm]", TOWER[0], 180, 345)
        if not ok:
            return
        y, ok = QInputDialog.getInt(self, "Cel", "Y [mm]", TOWER[1], -150, 150)
        if ok:
            self.session.watch_goal(captured, int(key), (x, y))

    def open_image(self):
        path = QFileDialog.getOpenFileName(self, "Kadr", "", "Obraz (*.png *.jpg *.jpeg *.bmp)")[0]
        if path:
            self.session.open_photo(path)

    def save_profile(self):
        path = QFileDialog.getSaveFileName(self, "Profil", "kamera.json", "JSON (*.json)")[0]
        if path:
            self.session.save_profile(path)

    def load_profile(self):
        path = QFileDialog.getOpenFileName(self, "Profil", "", "JSON (*.json)")[0]
        if path:
            self.session.load_profile(path)

    def lens(self):
        if self.raw is None:
            raise Fault(Code.PICTURE_MISSING)
        paths = QFileDialog.getOpenFileNames(
            self, "Minimum 6 ujęć • 9 × 6 narożników wewnętrznych", "", "Obrazy (*.png *.jpg *.jpeg *.bmp)"
        )[0]
        if paths:
            self.session.calibrate(paths)

    def save_report(self):
        if not self.current:
            raise Fault(Code.MEASURE_NONE)
        name = f"podstawa-{self.measurement.time[:19].replace(':', '')}.json"
        path = QFileDialog.getSaveFileName(self, "Raport pomiaru", name, "JSON (*.json)")[0]
        if path:
            self.session.save_measurement(path)
            self.info.setText(f"Zapisano {Path(path).name} i klatkę PNG obok.")

    def replay_report(self):
        path = QFileDialog.getOpenFileName(self, "Raport pomiaru", "", "JSON (*.json)")[0]
        if path:
            self.session.replay(path)

    def resume_tower(self):
        fields, ok = FieldEditor.ask(self, layer_limit(self.session.cfg), "auto" + self.anchor)
        if not ok:
            return
        proposal = self.session.propose_resume(fields)
        summary = (
            f"{describe(proposal.model)}\n"
            f"Widoczne pola · {', '.join(map(str, proposal.visible)) or 'brak'}\n"
            f"Tylko wpis ręczny · {', '.join(map(str, proposal.manual)) or 'brak'}\n"
            f"Luźne klocki · {len(proposal.loose)}\nCzy lista obejmuje wszystkie zajęte pola?"
        )
        answer = QMessageBox.question(
            self, "Potwierdź stan wieży", summary, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if answer == QMessageBox.Yes:
            self.session.confirm_resume(proposal)

    def save_latency(self):
        path = QFileDialog.getSaveFileName(self, "Opóźnienia", "opoznienia.csv", "CSV (*.csv)")[0]
        if path:
            atomic(path, self.latency.csv())
            self.monitor.setText(str(self.latency))

    def save_change(self):
        if self.scene_change is None:
            raise ValueError("Brak zapisanej zmiany sceny.")
        path = QFileDialog.getSaveFileName(self, "Zmiana sceny", "zmiana-sceny.json", "JSON (*.json)")[0]
        if path:
            atomic(path, json.dumps(self.scene_change, ensure_ascii=False, allow_nan=False, indent=2))

    def done(self, code):
        self.session.close()
        super().done(code)


# Widok i testy czytają stan wprost z sesji. Kopia w oknie mogłaby się od niej różnić.
for _name in (
    "jenga camera stamp latency raw origin profile setting auto_map mat tracks camera_xyz height_for "
    "evidence measurement anchor current replans reordered selected batch tower_result result_plan scene_change "
    "stop reset corner map_colors example platform_demo recovery measure_base finish"
).split():
    setattr(Vision, _name, Shared(_name))


def transfer(w, items, batches):
    w.motion.clear()
    w.objects = list(items)
    w.options["stl"].setChecked(True)
    w.options["focus"].setChecked(False)
    w.options["cloud"].setChecked(False)
    w.cad.explode.setChecked(False)
    w.enter()
    w.draw()
    if w.cad.active:
        w.cad.preset("Perspektywa")
        w.cad.r.camera.az = -12
        w.cad.r.camera.el = 42
        w.cad.r.camera.span = 930
        w.cad.r.camera.center = np.array([125.0, 0.0, 135.0])
    if batches:
        samples = list(playback(batches))

        def run(frames):
            finished = False
            try:
                for (q, dt), (_, _, scene, index) in zip(frames, samples, strict=True):
                    w.objects = scene[:-1]
                    w.motion.payload = Held(scene[-1])
                    w.statusBar().showMessage(f"Układanie   {index} / {len(batches)}", 1000)
                    yield q, dt
                finished = True
                w.statusBar().showMessage("Zakończono układanie", 5000)
            finally:
                w.motion.payload = None
                w.objects = list(batches[-1][-1][2] if finished else items)
                w.refresh.start()

        w.play(samples, run, collision=False)


def install(w):
    menu = w.commands.menu("Wizja")

    def start(mode):
        w.stop()
        dialog = Vision(w)
        dialog.mode.setCurrentIndex(mode)
        if dialog.exec() and dialog.tower_result:
            from .jenga_ui import Tower

            review = Tower(w)
            review.preview(dialog.result_plan)
            review.exec()
            review.deleteLater()
        elif dialog.result() == QDialog.Accepted:
            transfer(w, dialog.selected, dialog.batch)
            if dialog.reordered or dialog.replans:
                w.statusBar().showMessage(
                    f"Przeliczenia: {dialog.replans} • odwrócona kolejność: {'tak' if dialog.reordered else 'nie'}",
                    9000,
                )
        dialog.deleteLater()

    w.commands.add("vision.colors", "Kolory i figury", lambda: start(0), menu)
    w.commands.add("vision.jenga", "Klocki Jenga", lambda: start(1), menu)

"""Live camera, calibration, detections and transfer to the simulation."""

from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PySide6.QtCore import QIODevice, QSaveFile, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from host.vision.camera import _open_camera

from .vision import Held, Profile, Tracker, annotated, automatic, calibrate, demo, identify, playback
from .watch import Observer, board_demo, changed, locate, retry


def image_file(path):
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Nie można odczytać obrazu.")
    return img


class Camera(QThread):
    def __init__(self, index, cfg):
        super().__init__()
        self.index = index
        self.cfg = cfg
        self.latest = None
        self.error = ""

    def run(self):
        cap = None
        try:
            cap = _open_camera(cv2, self.index, self.cfg)
            while not self.isInterruptionRequested():
                ok, img = cap.read()
                if not ok:
                    raise OSError("Brak obrazu. Sprawdź kamerę i jej numer.")
                self.latest = (monotonic(), img)
        except (OSError, cv2.error) as exc:
            self.error = str(exc)
        finally:
            if cap is not None:
                cap.release()


class Worker(QThread):
    pickup = Signal(int, int)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.error = ""
        self.result = None

    def run(self):
        try:
            self.result = self.fn(self.isInterruptionRequested)
        except Exception as exc:  # noqa: BLE001 - handle errors in the Qt thread
            self.error = str(exc)


class Board(QLabel):
    def __init__(self, parent):
        super().__init__("Wybierz kamerę, zdjęcie albo demonstrację.")
        self.owner = parent
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(310, 380)
        self.setSizePolicy(self.sizePolicy().Policy.Ignored, self.sizePolicy().Policy.Ignored)
        self.setStyleSheet("background:#0d1722;color:#bceae5;border-radius:6px")
        self.original = None

    def paint_frame(self, img):
        self.original = QPixmap.fromImage(
            QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_BGR888)
        )
        self.fit()

    def fit(self):
        if self.original is not None:
            self.setPixmap(self.original.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        self.fit()

    def mousePressEvent(self, event):
        if self.original is None or not self.owner.setting or event.button() != Qt.LeftButton:
            return
        size = self.pixmap().size()
        x = (event.position().x() - (self.width() - size.width()) / 2) / size.width()
        y = (event.position().y() - (self.height() - size.height()) / 2) / size.height()
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.owner.corner(x * self.original.width(), y * self.original.height())


class Vision(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Robot Arm Studio   /   Widzenie komputerowe")
        self.resize(990, 650)
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.poll)
        self.camera = None
        self.worker = None
        self.raw = None
        self.profile = None
        self.setting = False
        self.tracks = []
        self.tracker = Tracker()
        self.auto_map = False
        self.observer = Observer()
        self.replans = 0
        self.reordered = False
        self.tower_result = None
        self.plan_mode = None
        self.batch = None
        self.selected = []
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
        self.mode.currentIndexChanged.connect(self.switch)
        self.grid.addWidget(self.mode, 0, 1, 1, 2)
        self.index = QSpinBox()
        self.index.setRange(0, 20)
        self.index.setPrefix("Kamera   ")
        self.index.setValue(w.cfg.camera.index)
        self.grid.addWidget(self.index, 1, 1)
        self.cam_btn = self.button(1, 2, "Włącz kamerę", self.toggle)
        self.button(2, 1, "Otwórz zdjęcie", self.open_image)
        self.button(2, 2, "Demonstracja", self.example)
        self.button(3, 1, "Kalibruj matę", self.reset)
        self.button(3, 2, "Obiektyw • szachownica", self.lens)
        self.button(4, 1, "Wczytaj profil", self.load)
        self.button(4, 2, "Zapisz profil", self.save)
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
        self.button(11, 2, "Zamknij", self.reject)
        self.monitor = QLabel()
        self.monitor.setWordWrap(True)
        self.grid.addWidget(self.monitor, 11, 0, 1, 2)
        self.enable()

    @property
    def jenga(self):
        return self.mode.currentIndex() == 1

    def button(self, r, c, text, fn):
        b = QPushButton(text)
        b.clicked.connect(lambda: self.guard(fn))
        self.actions.append(b)
        self.grid.addWidget(b, r, c)
        return b

    def guard(self, fn):
        try:
            fn()
        except (OSError, cv2.error, ValueError, TypeError, KeyError, OverflowError) as e:
            self.info.setText(str(e))

    def enable(self):
        idle = self.worker is None
        for b in self.actions[:-1]:
            b.setEnabled(idle)
        self.mode.setEnabled(idle)
        self.index.setEnabled(idle and self.camera is None)
        ok = idle and bool(self.tracks) and not self.setting
        self.watch.setEnabled(ok and self.camera is not None)
        self.scene.setEnabled(ok)
        self.sort.setEnabled(ok and (not self.jenga or len(self.tracks) <= 3))
        self.shape.setText("Wieża z obrazu" if self.jenga else "Sortuj według kształtu")
        self.shape.setEnabled(ok and (not self.jenga or (self.auto_map and len(self.tracks) <= 9)))
        self.board_demo_btn.setText("Demo 9 klocków" if self.jenga else "Demo platformy")
        self.sort.setText("Ułóż stos" if self.jenga else "Sortuj według koloru")

    def platform_demo(self):
        self.stop()
        from .scattered import demo_scattered

        self.raw = demo_scattered() if self.jenga else board_demo()
        self.profile = None
        self.map_colors()

    def map_colors(self):
        if self.raw is None:
            raise ValueError("Otwórz zdjęcie lub włącz kamerę.")
        if self.profile is None:
            self.profile = Profile(self.raw.shape[1::-1], [])
        self.auto_map = True
        self.setting = False
        self.switch()

    def observe(self):
        ids = [str(k) for k, _ in self.tracks]
        if not ids:
            return
        captured = list(self.tracks)
        key, ok = QInputDialog.getItem(self, "Obserwacja", "ID obiektu lub szczytu stosu", ids, 0, False)
        if not ok:
            return
        x, ok = QInputDialog.getInt(self, "Cel", "X [mm]", 160, 30, 270)
        if not ok:
            return
        y, ok = QInputDialog.getInt(self, "Cel", "Y [mm]", 95, -150, 150)
        if ok:
            self.observer.remember(captured, int(key), (x, y))
            self.monitor.setText(f"Obserwacja ID {key} • cel {x}, {y} mm")

    def switch(self):
        self.observer = Observer()
        self.monitor.clear()
        self.tracker = Tracker()
        if self.raw is not None:
            self.analyze()
        self.enable()

    def stop(self):
        self.timer.stop()
        if self.camera:
            self.camera.requestInterruption()
            self.camera.wait()
            self.camera = None
        self.cam_btn.setText("Włącz kamerę")
        self.enable()

    def toggle(self):
        if self.camera:
            self.stop()
            self.info.setText("Zatrzymano na ostatniej klatce.")
            return
        self.raw = self.profile = None
        self.invalidate()
        self.setting = False
        self.board.original = None
        self.board.setText("Otwieranie kamery…")
        self.stamp = 0
        self.camera = Camera(self.index.value(), self.w.cfg)
        self.camera.start()
        self.cam_btn.setText("Zatrzymaj kamerę")
        self.timer.start()
        self.enable()

    def poll(self):
        if self.camera is None:
            return
        if self.camera.error:
            error = self.camera.error
            self.stop()
            self.raw = None
            self.setting = False
            self.invalidate()
            self.info.setText(error)
            return
        latest = self.camera.latest
        if latest is None or latest[0] == self.stamp:
            if self.stamp and monotonic() - self.stamp > 1:
                self.invalidate()
                self.observer.hits = self.observer.scatter = 0
                self.monitor.setText("Brak świeżych klatek")
            return
        self.stamp, frame = latest
        if self.raw is None or frame.shape != self.raw.shape:
            self.raw = frame
            self.profile = None
            try:
                locate(frame)
            except (ValueError, cv2.error):
                self.reset()
            else:
                self.map_colors()
        else:
            self.raw = frame
            self.analyze()

    def invalidate(self):
        self.tracks = []
        self.table.setRowCount(0)
        self.enable()

    def reset(self):
        self.auto_map = False
        self.observer = Observer()
        self.monitor.clear()
        if self.raw is None:
            raise ValueError("Najpierw wybierz obraz.")
        if not self.profile:
            self.profile = Profile(self.raw.shape[1::-1], [])
        self.profile.corners = []
        self.setting = True
        self.tracker = Tracker()
        self.analyze()

    def corner(self, x, y):
        self.profile.corners.append([x, y])
        self.setting = len(self.profile.corners) < 4
        self.analyze()

    def analyze(self):
        try:
            corrected = self.profile.correct(self.raw)
            if self.auto_map:
                self.profile.corners = []
                self.profile.corners = locate(corrected)
            if self.setting:
                self.invalidate()
                img = corrected.copy()
                for x, y in self.profile.corners:
                    cv2.circle(img, (round(x), round(y)), 6, (40, 220, 210), -1)
                self.board.paint_frame(img)
                self.info.setText(
                    f"Kliknij narożnik {len(self.profile.corners) + 1}/4. Kolejność: lewy górny, prawy górny, prawy dolny, lewy dolny."
                )
                return
            items, mat = identify(corrected, self.profile.corners, self.jenga, wide=self.auto_map)
            self.tracks = self.tracker.update(items)
            if self.camera and self.observer.reference:
                self.monitor.setText(self.observer.update(self.tracks, self.jenga))
            preview = annotated(mat, self.tracks)
            if self.jenga and self.auto_map:
                from .scattered import overlay

                overlay(preview)
            self.board.paint_frame(preview)
            self.table.setRowCount(len(items))
            for row, (idx, obj) in enumerate(self.tracks):
                label = f"{obj.color} • {obj.shape}" if hasattr(obj, "color") else "Jenga"
                for col, text in enumerate(
                    [
                        str(idx),
                        label,
                        f"{obj.x:.1f}",
                        f"{obj.y:.1f}",
                        f"{obj.length:.1f} × {obj.width:.1f}",
                        f"{obj.yaw:.1f}°",
                    ]
                ):
                    self.table.setItem(row, col, QTableWidgetItem(text))
            self.info.setText(
                ("4 kolory • " if self.auto_map else "")
                + f"Wykryto {len(items)}    /    "
                + ("Pole 365 × 730 mm    /    " if self.auto_map else "Mata 240 × 300 mm    /    ")
                + ("Korekcja obiektywu" if self.profile.matrix is not None else "Bez korekcji obiektywu")
            )
            self.enable()
        except (cv2.error, ValueError, TypeError) as exc:
            self.invalidate()
            self.observer.hits = self.observer.scatter = 0
            self.monitor.setText("Obserwacja wstrzymana")
            self.board.paint_frame(self.raw)
            self.info.setText(str(exc))

    def example(self):
        self.stop()
        self.auto_map = False
        self.raw, corners = demo(self.jenga)
        self.profile = Profile(self.raw.shape[1::-1], corners)
        self.setting = False
        self.switch()

    def open_image(self):
        path = QFileDialog.getOpenFileName(self, "Kadr", "", "Obraz (*.png *.jpg *.jpeg *.bmp)")[0]
        if path:
            image = image_file(path)
            self.stop()
            self.raw = image
            self.profile = None
            try:
                locate(image)
            except (ValueError, cv2.error):
                self.reset()
            else:
                self.map_colors()

    def save(self):
        if self.setting or self.raw is None:
            raise ValueError("Najpierw zaznacz narożniki maty.")
        raw = self.profile.dumps().encode()
        Profile.loads(raw, self.raw)
        path = QFileDialog.getSaveFileName(self, "Profil", "kamera.json", "JSON (*.json)")[0]
        if path:
            f = QSaveFile(path)
            if not f.open(QIODevice.WriteOnly) or f.write(raw) != len(raw) or not f.commit():
                raise OSError(f.errorString())

    def load(self):
        if self.raw is None:
            raise ValueError("Wybierz kadr lub włącz kamerę.")
        path = QFileDialog.getOpenFileName(self, "Profil", "", "JSON (*.json)")[0]
        if path:
            self.profile = Profile.loads(Path(path).read_text(encoding="utf-8"), self.raw)
            self.auto_map = False
            self.setting = False
            self.switch()

    def lens(self):
        if self.raw is None:
            raise ValueError("Otwórz kadr lub uruchom kamerę przed kalibracją.")
        paths = QFileDialog.getOpenFileNames(
            self, "Minimum 6 ujęć • 9 × 6 narożników wewnętrznych", "", "Obrazy (*.png *.jpg *.jpeg *.bmp)"
        )[0]
        if paths:

            def job(cancel):
                def photos():
                    for p in paths:
                        if cancel():
                            raise InterruptedError("Anulowano")
                        yield image_file(p)

                return calibrate(photos())

            self.work(job, True)

    def finish(self, mode):
        if self.camera:
            self.poll()
            if not self.camera or monotonic() - self.stamp > 1:
                raise ValueError("Brak aktualnego obrazu.")
        if mode == "tower" and not (self.jenga and self.auto_map):
            raise ValueError("Wieża wymaga mapowania czterech kolorów.")
        self.replans = 0
        self.plan_mode = mode
        self.reference = list(self.tracks)
        self.selected = [obj for _, obj in self.tracks]
        if not self.selected:
            raise ValueError("Brak obiektów.")
        if mode is None:
            self.stop()
            self.accept()
        else:
            self.plan()

    def plan(self):
        items = list(self.selected)
        cfg = self.w.cfg
        mode = self.plan_mode
        if mode == "tower":
            from .scattered import plan_scattered

            tracks = list(self.reference)
            self.work(lambda cancel: plan_scattered(cfg, tracks, cancel, self.worker.pickup.emit), False)
        else:
            self.work(lambda cancel: retry(items, cfg, mode, cancel, automatic), False)

    def pickup(self, key, position):
        self.monitor.setText(f"Sprawdzam ID {key} → pole {position} • symulacja offline")

    def work(self, fn, lens):
        self.timer.stop()
        self.worker = Worker(fn)
        self.lens_job = lens
        self.worker.pickup.connect(self.pickup)
        self.worker.finished.connect(self.complete)
        self.info.setText(
            "Obliczanie kalibracji…" if lens else "Kontrola ruchu i kontaktów przed odtworzeniem…"
        )
        self.enable()
        self.worker.start()

    def complete(self):
        lens = self.lens_job
        worker = self.worker
        self.worker = None
        self.enable()
        if self.camera:
            self.timer.start()
        if not lens and self.camera:
            old_stamp = self.stamp
            self.poll()
            if not self.camera or not self.tracks or self.stamp == old_stamp or monotonic() - self.stamp > 1:
                self.info.setText("Brak aktualnej obserwacji. Plan odrzucony.")
                return
            if self.plan_mode == "tower" and not self.auto_map:
                self.info.setText("Utracono mapowanie platformy.")
                return
            if changed(self.reference, self.tracks):
                if self.replans >= 2:
                    self.info.setText("Scena w ruchu. Zatrzymano po dwóch przeliczeniach.")
                    return
                self.replans += 1
                self.reference = list(self.tracks)
                self.selected = [obj for _, obj in self.tracks]
                self.monitor.setText(f"Zmiana sceny • przeliczanie {self.replans}/2")
                self.plan()
                return
        if worker.error:
            self.info.setText(worker.error)
        elif lens:
            profile, rms = worker.result
            if tuple(profile.size) != self.raw.shape[1::-1]:
                self.info.setText("Rozmiar zdjęć różni się od kadru.")
                return
            self.profile = profile
            self.reset()
            self.info.setText(
                f"RMS {rms:.3f} px. Kliknij narożniki od lewego górnego zgodnie z ruchem zegara."
            )
        elif self.plan_mode == "tower":
            self.tower_result = worker.result
            self.tower_result[1]["replans"] = self.replans
            self.stop()
            self.accept()
        else:
            self.batch, self.reordered = worker.result
            if self.reordered:
                self.selected.reverse()
            self.stop()
            self.accept()

    def done(self, code):
        self.stop()
        if self.worker:
            self.worker.requestInterruption()
            self.worker.wait()
        super().done(code)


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
    menu = w.menuBar().addMenu("Wizja")

    def start(mode):
        w.stop()
        dialog = Vision(w)
        dialog.mode.setCurrentIndex(mode)
        if dialog.exec() and dialog.tower_result:
            from .jenga_ui import Tower

            review = Tower(w)
            review.preview(*dialog.tower_result)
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

    menu.addAction("Kolory i figury", lambda: start(0))
    menu.addAction("Klocki Jenga", lambda: start(1))

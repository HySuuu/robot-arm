"""Offline program editor and six-axis teaching controls."""

from dataclasses import fields
import json
import os

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .blocks import OPS, compile_blocks, profile, smooth

KEYS = "ADSWFGRTHYJK"
HINTS = {
    "Oś": ("Numer osi i kąt lub zmienna", "1 120"),
    "Czekaj": ("Milisekundy", "500"),
    "Ustaw": ("Zmienna i wartość", "x 90"),
    "Dodaj": ("Zmienna i przyrost", "x 10"),
    "Jeśli ≥": ("Zmienna i próg", "x 90"),
    "Powtórz": ("Liczba powtórzeń", "2"),
}


class Stick(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(86, 86)
        self.xy = (0.0, 0.0)

    def mousePressEvent(self, e):
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        p = e.position() - QPointF(self.rect().center())
        r = min(self.width(), self.height()) * 0.35
        self.xy = tuple(max(-1, min(1, x / r)) for x in (p.x(), -p.y()))
        self.update()

    def mouseReleaseEvent(self, e):
        self.xy = (0.0, 0.0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = min(self.width(), self.height()) * 0.35
        c = QPointF(self.rect().center())
        p.setPen(QColor("#748899"))
        p.drawEllipse(c, r, r)
        p.setBrush(QColor("#15b9ac"))
        p.drawEllipse(c + QPointF(self.xy[0] * r, -self.xy[1] * r), 11, 11)


def axes(device):
    x, y, u, v = [device.get_axis(i) / 32768 for i in range(4)]
    return [
        x,
        -y,
        u,
        -v,
        int(device.get_button(10)) - int(device.get_button(9)),
        (device.get_axis(5) - device.get_axis(4)) / 32768,
    ]


def button(layout, name, fn):
    b = QPushButton(name)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    layout.addWidget(b)
    return b


class Console(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Programowanie   /   Symulator")
        self.resize(510, 570)
        self.keys = set()
        self.device = None
        self.recording = False
        self.track = []
        self.clips = {}
        outer = QVBoxLayout(self)
        tabs = self.tabs = QTabWidget()
        outer.addWidget(tabs)

        def page(title):
            widget = QWidget()
            tabs.addTab(widget, title)
            return QVBoxLayout(widget)

        edit = page("Bloki")
        palette = QGridLayout()
        edit.addLayout(palette)
        for i, op in enumerate(OPS):
            b = QPushButton(op)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _, o=op: self.add(o))
            palette.addWidget(b, i // 3, i % 3)
        edit.addWidget(QLabel("Przeciągnij, aby zmienić kolejność • Dwuklik edytuje blok"))
        self.blocks = QListWidget()
        self.blocks.setDragDropMode(QAbstractItemView.InternalMove)
        self.blocks.itemDoubleClicked.connect(self.modify)
        edit.addWidget(self.blocks)
        row = QHBoxLayout()
        edit.addLayout(row)
        button(row, "Usuń", lambda: self.blocks.takeItem(self.blocks.currentRow()))
        button(row, "Wyczyść", self.blocks.clear)
        button(row, "Zapisz", self.save)
        button(row, "Wczytaj", self.load)
        button(edit, "▶  Uruchom program", self.run)
        teach = page("Demonstracja")
        teach.addWidget(QLabel("Kliknij drążek lub przytrzymaj klawisze w tym oknie."))
        bar = QHBoxLayout()
        teach.addLayout(bar)
        self.sticks = []
        for title in ("Podstawa A/D\nBark S/W", "Łokieć F/G\nNadgarstek R/T", "Obrót H/Y\nChwytak J/K"):
            col = QVBoxLayout()
            bar.addLayout(col)
            s = Stick()
            self.sticks.append(s)
            col.addWidget(s)
            col.addWidget(QLabel(title))
        self.pad = QCheckBox("Pad Xbox / PlayStation • drążki, LB/RB, LT/RT")
        self.pad.toggled.connect(self.connect_pad)
        teach.addWidget(self.pad)
        self.library = QComboBox()
        teach.addWidget(self.library)
        self.library.currentTextChanged.connect(self.select_clip)
        self.record = button(teach, "●  Nagraj ruch", self.toggle)
        button(
            teach,
            "▶  Odtwórz wygładzone nagranie",
            lambda: self.run([("Nagranie", self.library.currentText())]),
        )
        button(teach, "Dodaj nagranie do programu", lambda: self.add("Nagranie"))
        teach.addWidget(QLabel("Wybierz nagranie przed dodaniem bloku."))
        prefs = page("Profile gestów")
        self.users = QComboBox()
        self.users.setEditable(True)
        self.users.addItems(w.settings.value("operators", ["Domyślny"], type=list))
        prefs.addWidget(self.users)
        prefs.addWidget(
            QLabel(
                "Wpisz nazwę nowego profilu lub wybierz istniejący.\nZakresy wejściowe dla nagrań dłoni NPY / NPZ bez IK."
            )
        )
        self.boxes = []
        for title in ("Poziom X", "Pion Y", "Skala dłoni", "Pochylenie °", "Obrót °"):
            row = QHBoxLayout()
            prefs.addLayout(row)
            row.addWidget(QLabel(title))
            for _ in range(2):
                box = QDoubleSpinBox()
                box.setDecimals(4)
                box.setRange(-360, 360)
                row.addWidget(box)
                self.boxes.append(box)
        button(prefs, "Zapisz i zastosuj profil", self.apply)
        button(prefs, "Odtwórz gesty z pliku", w.replay)
        self.status = QLabel("Gotowy")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        button(outer, "■  Stop   /   Esc", self.halt)
        self.users.activated.connect(self.select)
        self.users.setCurrentText(w.settings.value("operator", "Domyślny"))
        self.select()
        self.load()
        self.clock = QTimer(self, interval=40)
        self.clock.timeout.connect(self.tick)
        tabs.currentChanged.connect(self.release)

    def select(self):
        default = [getattr(self.w.cfg.mapping, f.name).src for f in fields(self.w.cfg.mapping)]
        data = json.loads(self.w.settings.value("gestures/" + self.users.currentText(), json.dumps(default)))
        for box, x in zip(self.boxes, sum(data, [])):
            box.setValue(x)
        self.w.gesture_cfg = profile(self.w.cfg, data)
        self.w.settings.setValue("operator", self.users.currentText())

    def apply(self):
        name = self.users.currentText().strip()
        if not name or "/" in name or "\\" in name:
            return self.status.setText("Sprawdź nazwę profilu")
        data = [[a.value(), b.value()] for a, b in zip(self.boxes[::2], self.boxes[1::2])]
        try:
            self.w.gesture_cfg = profile(self.w.cfg, data)
        except ValueError as e:
            return self.status.setText(str(e))
        if self.users.findText(name) < 0:
            self.users.addItem(name)
        self.users.setCurrentText(name)
        self.w.settings.setValue("operators", [self.users.itemText(i) for i in range(self.users.count())])
        self.w.settings.setValue("operator", name)
        self.w.settings.setValue("gestures/" + name, json.dumps(data))
        self.status.setText("Aktywny profil • " + name)

    def insert(self, op, args, item=None):
        if item is None:
            item = QListWidgetItem(self.blocks)
        item.setData(Qt.UserRole, (op, args))
        item.setText(f"  {op}     {args}")
        item.setBackground(
            QColor(
                ["#135c78", "#70418c", "#865118", "#195f52"][
                    0
                    if OPS.index(op) < 5
                    else 1
                    if op in ("Ustaw", "Dodaj")
                    else 3
                    if op == "Nagranie"
                    else 2
                ]
            )
        )
        item.setForeground(QColor("white"))
        self.blocks.setCurrentItem(item)

    def add(self, op, item=None):
        args = ""
        if op == "Nagranie":
            if not self.clips:
                self.status.setText("Najpierw nagraj ruch")
                return
            args = self.library.currentText()
        elif op in HINTS or op == "Pozycja":
            title, default = HINTS.get(
                op, ("Sześć kątów w stopniach", " ".join(f"{x:.2f}" for x in self.w.q))
            )
            args, ok = QInputDialog.getText(
                self, op, title, text=item.data(Qt.UserRole)[1] if item else default
            )
            if not ok:
                return
        self.insert(op, args, item)

    def modify(self, item):
        self.add(item.data(Qt.UserRole)[0], item)

    def rows(self):
        return [self.blocks.item(i).data(Qt.UserRole) for i in range(self.blocks.count())]

    def save(self):
        self.w.settings.setValue("lesson", json.dumps([self.rows(), self.clips]))
        self.status.setText("Zapisano program i nagranie lokalnie")

    def load(self):
        rows, clips = json.loads(
            self.w.settings.value(
                "lesson",
                '[[["Powtórz","2"],["Otwórz",""],["Czekaj","400"],["Zamknij",""],["Koniec",""],["Startowa",""]],[]]',
            )
        )
        if isinstance(clips, list):
            clips = {"Ruch 1": clips} if clips else {}
        self.restore(rows, clips)

    def select_clip(self, name):
        self.track = self.clips.get(name, [])

    def restore(self, rows, clips):
        self.clips = clips
        self.library.clear()
        self.library.addItems(list(clips))
        self.library.setCurrentIndex(len(clips) - 1)
        self.select_clip(self.library.currentText())
        self.blocks.clear()
        for op, args in rows:
            self.insert(op, self.library.currentText() if op == "Nagranie" and not args else args)

    def run(self, rows=None):
        self.halt()
        try:
            frames = compile_blocks(self.w.cfg, self.w.q, self.rows() if rows is None else rows, self.clips)
        except ValueError as e:
            return self.status.setText(str(e))
        seconds = self.w.play(frames)
        self.activateWindow()
        self.status.setText(f"Program • {seconds:.2f} s" if seconds else "Sprawdź komunikat Studio")

    def toggle(self):
        if self.recording:
            self.track = smooth([*self.track, self.w.q.copy()])
            self.recording = False
            i = len(self.clips) + 1
            while f"Ruch {i}" in self.clips:
                i += 1
            name = f"Ruch {i}"
            self.clips[name] = self.track
            self.library.setEnabled(True)
            self.library.addItem(name)
            self.library.setCurrentText(name)
            self.record.setText("●  Nagraj ruch")
            self.status.setText(f"Wygładzono {len(self.track)} próbek")
        else:
            self.w.stop()
            self.track = [self.w.q.copy()]
            self.library.setEnabled(False)
            self.recording = True
            self.record.setText("■  Zakończ nagranie")

    def connect_pad(self, on):
        if not on:
            if self.device:
                self.device.quit()
            self.device = None
            return
        try:
            os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
            import pygame
            from pygame._sdl2 import controller

            self.pg = pygame
            pygame.display.init()
            controller.init()
            self.device = next(
                controller.Controller(i) for i in range(controller.get_count()) if controller.is_controller(i)
            )
            self.status.setText(self.device.name)
        except (ImportError, StopIteration, RuntimeError, OSError):
            self.pad.setChecked(False)
            self.status.setText("Brak zgodnego pada lub pygame-ce")

    def release(self):
        self.keys.clear()
        for s in self.sticks:
            s.mouseReleaseEvent(None)

    def halt(self):
        self.release()
        self.pad.setChecked(False)
        if self.recording:
            self.toggle()
        self.w.stop()

    def showEvent(self, e):
        self.clock.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.clock.stop()
        self.halt()
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.halt()
        elif self.tabs.currentIndex() == 1 and e.key() in map(ord, KEYS):
            self.keys.add(e.key())
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if not e.isAutoRepeat():
            self.keys.discard(e.key())
        super().keyReleaseEvent(e)

    def tick(self):
        if QApplication.activeWindow() != self or self.tabs.currentIndex() != 1:
            self.release()
        else:
            v = [x for s in self.sticks for x in s.xy]
            if self.device:
                try:
                    self.pg.event.pump()
                    if not self.device.attached():
                        raise RuntimeError
                    v = axes(self.device)
                except RuntimeError:
                    self.pad.setChecked(False)
                    self.status.setText("Odłączono pad")
                    return
            for i, (left, right) in enumerate(zip(KEYS[::2], KEYS[1::2])):
                v[i] = (ord(right) in self.keys) - (ord(left) in self.keys) or (
                    v[i] if abs(v[i]) > 0.15 else 0
                )
            if any(v):
                self.w.stop()
                self.w.pose(self.w.cfg.clamp_angles([x + 2 * d for x, d in zip(self.w.q, v)]))
        if self.recording:
            self.track.append(self.w.q.copy())
            self.status.setText(f"Nagrywanie • {len(self.track) * 0.04:.1f} s")
            if len(self.track) >= 7500:
                self.toggle()

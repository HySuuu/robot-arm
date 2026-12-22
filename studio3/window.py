from dataclasses import asdict
from math import ceil
from pathlib import Path

import cv2
from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QPalette, QPixmap, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from host.config import load_config
from host.simulation.assembly import draw_model
from host.simulation.playback import sequence
from host.simulation.scene import geometry, render

from . import __version__
from .cad import Viewport
from .offline import install
from .projects import Projects, atomic, decode, dump
from .style import icon, stylesheet
from .trajectory import keyframes, prepare


class Edit(QUndoCommand):
    def __init__(self, fn, a, b):
        super().__init__("Zmiana")
        self.fn, self.a, self.b = fn, a, b

    def undo(self):
        self.fn(self.a)

    def redo(self):
        self.fn(self.b)


class CPU(QLabel):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(120, 100)
        self.setSizePolicy(self.sizePolicy().Policy.Ignored, self.sizePolicy().Policy.Ignored)
        self.az, self.el, self.zoom = 35, 24, 1.18
        self.frame = None

    def render_pose(self):
        args = (self.w.q, self.w.cfg, self.az, self.el)
        flags = {k: a.isChecked() for k, a in self.w.options.items() if k != "ik"}
        if self.w.cad.draw(flags):
            return
        if flags.pop("stl"):
            try:
                img, hits = draw_model(
                    *args,
                    self.zoom,
                    objects=self.w.motion.objects,
                    path=self.w.motion.path,
                    prop=self.w.motion.payload,
                    **flags,
                )
            except (OSError, ValueError) as exc:
                self.w.failed.emit(str(exc))
                self.w.options["stl"].setChecked(False)
                img, hits = render(*args), []
        else:
            img, hits = render(*args), []
        self.setToolTip(str(hits))
        self.frame = QPixmap.fromImage(
            QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_BGR888)
        )
        self.fit()

    def fit(self):
        if self.frame:
            self.setPixmap(self.frame.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        self.fit()
        if hasattr(self.w, "cad") and self.w.cad.active:
            self.w.refresh.start()

    def mousePressEvent(self, e):
        self.press = self.last = e.position()

    def mouseReleaseEvent(self, e):
        if (
            self.w.cad.active
            and e.button() == Qt.LeftButton
            and (e.position() - self.press).manhattanLength() < 4
        ):
            self.w.cad.select(e.position())

    def mouseMoveEvent(self, e):
        d = e.position() - self.last
        self.last = e.position()
        if self.w.cad.active:
            self.w.cad.drag(d, e.buttons())
        else:
            self.az -= d.x() / 2
            self.el = max(-89, min(90, self.el + d.y() / 2))
        if not self.w.refresh.isActive():
            self.w.refresh.start()

    def wheelEvent(self, e):
        factor = 1.1 ** (e.angleDelta().y() / 120)
        if self.w.cad.active:
            c = self.w.cad.r.camera
            c.span = max(50, min(3600, c.span / factor))
        else:
            self.zoom = max(0.25, min(5, self.zoom * factor))
        if not self.w.refresh.isActive():
            self.w.refresh.start()


class Studio(QMainWindow):
    failed = Signal(str)

    def __init__(self, settings=None):
        super().__init__()
        self.cfg = load_config()
        self.q = self.cfg.rest_angles.copy()
        self.rows = []
        self.times = []
        self.settings = settings if settings is not None else QSettings("RobotArm", "Studio3")
        self.saved = None
        self.delay = self.settings.value("delay", 400, type=int)
        self.delay = max(50, min(5000, self.delay))

        self.history = QUndoStack(self)
        self.history.setUndoLimit(120)
        self.setWindowTitle(f"Robot Arm Studio {__version__}   /   Symulator offline")
        self.resize(self.screen().availableGeometry().size() * 0.86)
        self.failed.connect(lambda s: self.statusBar().showMessage(s, 10000))
        self.refresh = QTimer(self, singleShot=True, interval=16)
        self.refresh.timeout.connect(self.draw)
        self.timer = QTimer(self, singleShot=True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.home = QWidget()
        self.home.setObjectName("home")
        self.launch = QWidget()
        self.startbox = QVBoxLayout(self.launch)
        self.startbox.setSpacing(10)
        wrap = QVBoxLayout(self.home)
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setWidget(self.launch)
        self.launch.setObjectName("home")
        wrap.addWidget(scroller)
        self.startbox.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.home)
        self.view = CPU(self)
        self.stack.addWidget(self.view)
        self.bar = self.addToolBar("Studio")
        self.bar.setObjectName("tools")
        self.bar.setIconSize(self.bar.iconSize() * 0.78)
        self.bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.actions = self.menuBar().addMenu("Studio")
        self.panels = self.menuBar().addMenu("Panele")
        self.icons = {}
        self.panels.addAction(self.bar.toggleViewAction())
        self.panels.addAction("Przywróć układ", self.reset_layout)
        self.panels.addAction("Czas pozycji…", self.timing)
        for title, key, fn in [
            ("Start", "Ctrl+H", self.welcome),
            ("Otwórz", "Ctrl+O", self.open),
            ("Zapisz", "Ctrl+S", self.save),
            ("Cofnij", "Ctrl+Z", lambda: self.traverse(False)),
            ("Ponów", "Ctrl+Y", lambda: self.traverse(True)),
            ("Stop", "Esc", self.stop),
            ("Motyw", "Ctrl+T", lambda: self.theme(not self.dark)),
            (
                "Pełny ekran",
                "F11",
                lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen(),
            ),
        ]:
            a = QAction(title, self)
            self.icons[title] = a
            a.setShortcut(key)
            a.triggered.connect(lambda checked=False, f=fn: f())
            self.actions.addAction(a)
            self.bar.addAction(a)
        self.controls = self.dock("Osie", Qt.LeftDockWidgetArea)
        self.sliders = []
        for i, j in enumerate(self.cfg.joints):
            label = QLabel()
            s = QSlider(Qt.Horizontal)
            s.setRange(int(j.min_deg), int(j.max_deg))
            s.valueChanged.connect(lambda v, k=i: self.slide(k, v))
            s.sliderPressed.connect(lambda: setattr(self, "before", self.q.copy()))
            s.sliderReleased.connect(lambda: self.change(self.before, self.q))
            self.sliders.append((label, s))
            self.controls.addWidget(label)
            self.controls.addWidget(s)
        self.button(self.controls, "Pozycja spoczynkowa", lambda: self.change(self.q, self.cfg.rest_angles))
        self.timeline = self.dock("Sekwencja")
        self.listing = QListWidget()
        self.listing.setMinimumHeight(85)
        self.timeline.addWidget(self.listing)
        self.listing.itemDoubleClicked.connect(
            lambda item: self.change(self.q, self.rows[self.listing.row(item)])
        )
        self.button(
            self.timeline, "Dodaj pozycję", lambda: self.edit_rows(self.rows + [self.q.copy()])
        ).setObjectName("primary")
        self.button(self.timeline, "Zastąp zaznaczoną", self.replace_row)
        self.button(self.timeline, "Przesuń wyżej", lambda: self.move_row(-1))
        self.button(self.timeline, "Przesuń niżej", lambda: self.move_row(1))
        self.button(self.timeline, "Usuń pozycję", self.remove)
        self.button(
            self.timeline, "Odtwórz", lambda: self.play(keyframes(self.cfg, self.q, self.rows, self.times))
        )
        self.button(self.timeline, "Nagranie NPY / NPZ", self.replay)
        self.button(self.timeline, "Eksport PNG", self.png)
        install(self)
        self.cad = Viewport(self)
        from .lab import install as install_lab

        install_lab(self)
        from .motion import Motion

        self.motion = Motion(self)
        from .vision_ui import install as install_vision

        install_vision(self)
        from .control import Console

        self.console = Console(self)
        self.menuBar().addMenu("Programowanie").addAction("Bloki i sterowanie", self.open_console)
        from .balance_ui import launch_balance
        from .bench import launch
        from .dynamics_ui import launch_dynamics
        from .festival import launch_show
        from .jenga_ui import launch_tower

        mechanics = self.menuBar().addMenu("Mechanika")
        mechanics.addAction("Statyka i mapa obciążeń…", lambda: launch_balance(self))
        mechanics.addAction("Dynamika sekwencji…", lambda: launch_dynamics(self))
        mechanics.addAction("Jenga • podajnik i wieża…", lambda: launch_tower(self))
        self.menuBar().addMenu("Pokaz").addAction("Dla publiczności…", lambda: launch_show(self))

        self.menuBar().addMenu("Sprzęt").addAction("Stanowisko serwisowe…", lambda: launch(self))
        self.projects = Projects(self)
        self.default_state = self.saveState()
        self.saved = self.snapshot()
        self.info = QLabel()
        self.statusBar().addPermanentWidget(self.info)
        self.theme(self.settings.value("dark", True, type=bool))
        if self.settings.contains("geometry"):
            self.restoreGeometry(self.settings.value("geometry"))
        self.layout_state = self.settings.value("layout")
        self.pose(self.q)
        self.welcome()

    def reset_layout(self):
        self.restoreState(self.default_state)
        self.bar.show()
        for d in self.findChildren(QDockWidget):
            d.show()
        self.resizeDocks(self.findChildren(QDockWidget), [190, 255], Qt.Horizontal)

    def timing(self):
        ms, ok = QInputDialog.getInt(self, "Odtwarzanie", "Czas pozycji [ms]", self.delay, 50, 5000, 50)
        if ok:
            self.delay = ms
            self.edit_rows(self.rows, [ms / 1000] * len(self.rows))
            self.settings.setValue("delay", ms)

    def traverse(self, redo):
        self.stop()
        (self.history.redo if redo else self.history.undo)()

    def replace_row(self):
        i = self.listing.currentRow()
        if i >= 0:
            self.edit_rows(self.rows[:i] + [self.q.copy()] + self.rows[i + 1 :])
            self.listing.setCurrentRow(i)

    def move_row(self, delta):
        i = self.listing.currentRow()
        if i >= 0 and 0 <= i + delta < len(self.rows):
            rows = self.rows.copy()
            rows[i], rows[i + delta] = rows[i + delta], rows[i]
            times = self.times.copy()
            times[i], times[i + delta] = times[i + delta], times[i]
            self.edit_rows(rows, times)
            self.listing.setCurrentRow(i + delta)

    def snapshot(self):
        return dump(
            dict(
                format="robotarm",
                version=1,
                pose=self.q,
                rows=self.rows,
                times=self.times,
                delay=self.delay,
                objects=[asdict(o) for o in self.objects],
                blocks=self.console.rows(),
                clips=self.console.clips,
                camera=self.cad.camera_state(),
                layers={k: a.isChecked() for k, a in self.options.items()},
            )
        )

    def confirm(self):
        if self.snapshot() == self.saved:
            return True
        answer = QMessageBox.question(
            self,
            "Projekt",
            "Zapisać zmiany w projekcie?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if answer == QMessageBox.Save:
            self.save()
            return self.snapshot() == self.saved
        return answer == QMessageBox.Discard

    def dock(self, title, side=Qt.RightDockWidgetArea):
        d = QDockWidget(title, self)
        d.setObjectName(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        panel.setObjectName("panel")
        box = QVBoxLayout(panel)
        box.setAlignment(Qt.AlignTop)
        scroll.setWidget(panel)
        d.setWidget(scroll)
        self.addDockWidget(side, d)
        self.panels.addAction(d.toggleViewAction())
        return box

    def button(self, box, title, fn):
        b = QPushButton(title)
        b.clicked.connect(lambda: self.guard(fn))
        box.addWidget(b)
        return b

    def guard(self, fn):
        try:
            fn()
        except (
            cv2.error,
            ValueError,
            TypeError,
            KeyError,
            RuntimeError,
            OSError,
            IndexError,
            OverflowError,
        ) as e:
            self.failed.emit(str(e))

    def welcome(self):
        self.stop()
        if self.stack.currentIndex():
            self.layout_state = self.saveState()
        self.stack.setCurrentIndex(0)
        for d in self.findChildren(QDockWidget):
            d.hide()
        while self.startbox.count():
            self.startbox.takeAt(0).widget().deleteLater()
        self.info.clear()
        self.panels.setEnabled(False)

        def caption(text, style):
            label = QLabel(text)
            label.setObjectName(style)
            self.startbox.addWidget(label)

        caption(f"STUDIO   /   {__version__}     •     OFFLINE", "kicker")
        caption("Robot Arm", "heading")
        caption("Wybierz tryb pracy", "muted")
        self.button(self.startbox, "Sterowanie ręczne", lambda: self.enter("Osie")).setObjectName("primary")
        self.button(self.startbox, "Edycja sekwencji", lambda: self.enter("Sekwencja"))
        self.button(self.startbox, "Otwórz projekt", self.open)
        if self.recent():
            caption("OSTATNIE PROJEKTY", "kicker")
            for p in self.recent():
                self.button(self.startbox, Path(p).name[:38], lambda path=p: self.load(path)).setToolTip(p)

    def enter(self, title=None):
        if not self.stack.currentIndex():
            self.stack.setCurrentIndex(1)
            self.panels.setEnabled(True)
            for d in self.findChildren(QDockWidget):
                d.show()
            if self.layout_state:
                self.restoreState(self.layout_state)
        for d in self.findChildren(QDockWidget):
            if d.windowTitle() == title:
                d.show()
                d.raise_()
        self.refresh.start()

    def theme(self, dark):
        self.dark = dark
        self.settings.setValue("dark", dark)
        p = self.style().standardPalette()
        roles = (
            [
                ("Window", "#172130"),
                ("WindowText", "#edf4ff"),
                ("Button", "#26364b"),
                ("ButtonText", "#edf4ff"),
                ("Text", "#edf4ff"),
                ("Base", "#101927"),
                ("AlternateBase", "#192534"),
                ("PlaceholderText", "#8ea3ba"),
                ("ToolTipBase", "#192534"),
                ("ToolTipText", "#edf4ff"),
                ("Highlight", "#086b84"),
                ("HighlightedText", "#ffffff"),
            ]
            if dark
            else [
                ("Window", "#edf2f7"),
                ("WindowText", "#182638"),
                ("Button", "#ffffff"),
                ("ButtonText", "#182638"),
                ("Text", "#182638"),
                ("Base", "#ffffff"),
                ("AlternateBase", "#e2eaf2"),
                ("PlaceholderText", "#526578"),
                ("ToolTipBase", "#ffffff"),
                ("ToolTipText", "#182638"),
                ("Highlight", "#08776e"),
                ("HighlightedText", "#ffffff"),
            ]
        )
        for role, color in roles:
            p.setColor(getattr(QPalette, role), QColor(color))
        QApplication.setPalette(p)
        self.setStyleSheet(stylesheet(dark))
        for title, action in self.icons.items():
            action.setIcon(icon(title, dark))

    def slide(self, i, v):
        self.stop()
        q = self.q.copy()
        q[i] = v
        if self.sliders[i][1].isSliderDown():
            self.pose(q)
        else:
            self.change(self.q, q)

    def change(self, a, b):
        self.stop()
        if list(a) != list(b):
            self.history.push(Edit(self.pose, list(a), list(b)))

    def pose(self, q):
        self.q = list(q)
        for (label, s), v, name in zip(
            self.sliders, q, ("Podstawa", "Bark", "Łokieć", "Nadgarstek", "Obrót", "Chwytak")
        ):
            s.blockSignals(True)
            s.setValue(round(v))
            s.blockSignals(False)
            label.setText(f"{name}    {v:.1f}°")
        if not self.refresh.isActive():
            self.refresh.start()

    def draw(self):
        if self.stack.currentIndex():
            xyz = geometry(self.q, self.cfg)[0][-1]
            self.guard(self.view.render_pose)
            self.info.setText(
                "TCP   %.1f   %.1f   %.1f mm    /    %s" % (*xyz, "OpenGL" if self.cad.active else "CPU")
            )

    def edit_rows(self, rows, times=None):
        self.stop()
        if times is None:
            times = self.times[: len(rows)] + [self.delay / 1000] * max(0, len(rows) - len(self.times))
        self.history.push(Edit(lambda state: self.populate(*state), (self.rows, self.times), (rows, times)))

    def populate(self, rows, times):
        self.times = times
        self.rows = rows
        self.listing.clear()
        self.listing.addItems(
            [
                f"{i:02}  {times[i - 1]:.2f}s   " + "  ".join(f"{v:.0f}" for v in q)
                for i, q in enumerate(rows, 1)
            ]
        )
        if rows:
            self.listing.setCurrentRow(len(rows) - 1)

    def remove(self):
        i = self.listing.currentRow()
        if i >= 0:
            self.edit_rows(self.rows[:i] + self.rows[i + 1 :], self.times[:i] + self.times[i + 1 :])

    def stop(self):
        self.cad.rotator.stop()
        self.timer.stop()
        previous = getattr(self, "stream", None)
        if hasattr(previous, "close"):
            previous.close()
        self.stream = iter(())

    def play(self, stream, decorate=None, *, collision=True):
        self.stop()
        if collision:
            self.motion.clear()
        try:
            approach, frames = prepare(self.cfg, self.q, stream)
            if not frames:
                return 0
            from .planner import Planner

            job = self.motion.job
            margin = job.options.get("margin", 0) if job and not collision else 0
            checker = Planner(self.cfg, self.motion.objects, margin=margin, tooling=True)
            last = self.q
            samples = approach + frames if collision else approach + frames[:1]
            from PySide6.QtWidgets import QProgressDialog

            progress = QProgressDialog("Kontrola trasy…", "Anuluj", 0, len(samples), self)
            progress.setWindowModality(Qt.ApplicationModal)
            progress.setMinimumDuration(1000 if len(samples) > 300 else 60000)
            try:
                for i, (q, _) in enumerate(samples):
                    if i % 20 == 0:
                        progress.setValue(i)
                        if progress.wasCanceled():
                            return 0
                    if not checker.edge(last, q):
                        detail = f" • {checker.hit[0]} / obiekt {checker.hit[1]}" if checker.hit else ""
                        raise ValueError(f"Ryzyko kolizji na trasie lub dojeździe • próbka {i + 1}{detail}")
                    last = q
            finally:
                progress.close()
                progress.deleteLater()
        except (
            ValueError,
            TypeError,
            RuntimeError,
            OSError,
            OverflowError,
            IndexError,
            KeyError,
            cv2.error,
        ) as error:
            self.failed.emit(str(error))
            return 0

        def playback():
            yield from approach
            yield from (decorate(frames) if decorate else frames)

        self.stream = playback()
        self.step()
        return sum(dt for _, dt in approach + frames)

    def step(self):
        try:
            q, dt, *_ = next(self.stream)
            self.pose(q)
            self.timer.start(max(1, ceil(dt * 1000)))
        except StopIteration:
            self.stop()
        except (
            cv2.error,
            ValueError,
            TypeError,
            KeyError,
            RuntimeError,
            OSError,
            IndexError,
            OverflowError,
        ) as e:
            self.stop()
            self.failed.emit(str(e))

    def open_console(self):
        self.enter()
        self.console.show()
        self.console.raise_()
        self.console.activateWindow()

    def replay(self):
        p = QFileDialog.getOpenFileName(self, "Nagranie", "", "Nagrania (*.npy *.npz)")[0]
        if p:
            self.play(sequence(Path(p), self.gesture_cfg, self.options["ik"].isChecked()))

    def png(self):
        p = QFileDialog.getSaveFileName(self, "Eksport", "model.png", "PNG (*.png)")[0]
        if p:
            self.view.render_pose()
        if p and not self.view.frame.save(p, "PNG"):
            raise OSError("Błąd zapisu PNG")

    def recent(self):
        return self.settings.value("recent", [], type=list)

    def remember(self, p):
        self.settings.setValue("recent", ([p] + [x for x in self.recent() if x != p])[:6])

    def open(self):
        p = QFileDialog.getOpenFileName(self, "Projekt lub R2", "", "Studio (*.robotarm *.json)")[0]
        if p:
            self.guard(lambda: self.load(p))

    def load(self, p, recovered=False):
        data = decode(p, self.cfg, self.delay)
        self.projects.add(dump(data), ("Odzyskany" if recovered else Path(p).name), recovered)
        if not recovered:
            self.remember(str(p))

    def save(self):
        p = QFileDialog.getSaveFileName(self, "Projekt", "projekt.robotarm", "Studio (*.robotarm)")[0]
        if p:
            self.guard(lambda: self.write(p if p.lower().endswith(".robotarm") else p + ".robotarm"))

    def write(self, p):
        self.console.halt()
        raw = self.snapshot()
        atomic(p, raw)
        self.remember(str(p))
        self.history.setClean()
        self.saved = raw
        self.projects.tabs.setTabText(self.projects.index, Path(p).name)
        self.guard(self.projects.backup)

    def closeEvent(self, e):
        if not self.projects.finish():
            e.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        state = self.saveState() if self.stack.currentIndex() else self.layout_state
        if state:
            self.settings.setValue("layout", state)
        self.refresh.stop()
        self.cad.shutdown()
        super().closeEvent(e)

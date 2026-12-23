from dataclasses import replace
from math import ceil
from pathlib import Path

import cv2
from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPalette, QPixmap, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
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

from host import build_info
from host.config import load_config
from host.simulation.assembly import assembly, draw_model, hardware, placement, spring_meshes
from host.simulation.camera import orbit
from host.simulation.playback import sequence
from host.simulation.scene import geometry, render
from host.simulation.wires import SLACK
from host.simulation.workbench import record

from . import __version__
from .actions import Actions, Edit
from .arrange import shown
from .cad import Viewport
from .export import png
from .layout import Layouts
from .offline import install
from .projects import Projects, atomic, decode, dump
from .screens import sharp
from .style import icon, stylesheet
from .tasks import stop_all
from .trajectory import keyframes, prepare


class CPU(QLabel):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(120, 100)
        self.setSizePolicy(self.sizePolicy().Policy.Ignored, self.sizePolicy().Policy.Ignored)
        self.az, self.el, self.zoom = 35, 24, 1.18
        self.grabbed = False
        self.frame = None
        self.solid = None  # funkcja z siatkami i rzut obrazu CPU

    def render_pose(self):
        args = (self.w.q, self.w.cfg, self.az, self.el)
        flags = {k: a.isChecked() for k, a in self.w.options.items() if k != "ik"}
        if self.w.cad.draw(flags):
            return
        self.solid = None
        if flags.pop("stl"):
            chosen = self.w.cad.selected
            try:
                img, hits = draw_model(
                    *args,
                    self.zoom,
                    objects=self.w.motion.objects,
                    path=self.w.motion.path,
                    prop=self.w.motion.payload,
                    chosen=f"SC{chosen[7:]}" if chosen and chosen.startswith("Obiekt ") else chosen,
                    **flags,
                )
                self.solid = self.solids(flags)
            except (OSError, ValueError) as exc:
                self.w.failed.emit(str(exc))
                self.w.options["stl"].setChecked(False)
                img, hits = render(*args), []
        else:
            img, hits = render(*args), []
        self.setToolTip(" • ".join(" / ".join(map(shown, pair)) for pair in hits[:4]))
        self.frame = QPixmap.fromImage(
            QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_BGR888)
        )
        self.fit()

    def solids(self, flags):
        """Siatki i rzut ostatniego obrazu CPU, potrzebne do wskazywania myszą."""
        w = self.w
        parts, tip, _ = assembly(w.q, w.cfg)
        objects, payload = list(w.motion.objects), w.motion.payload
        view = placement(parts, self.az, self.el, self.zoom, flags["focus"], flags["equipment"])

        def build():
            extra = hardware(parts.frames, flags["wires"]) if flags["equipment"] else {}
            extra.update(spring_meshes(parts.frames))
            meshes = {**parts, **{name: tri for name, (tri, _) in extra.items()}}
            meshes.update({f"SC{i}": o.mesh() for i, o in enumerate(objects, 1)})
            if payload is not None:
                meshes["klocek"] = payload(tip, parts.frames[2])
            return meshes

        return build, view

    def fit(self):
        if self.frame:
            self.setPixmap(sharp(self.frame, self))

    def resizeEvent(self, e):
        self.fit()
        if hasattr(self.w, "cad") and self.w.cad.active:
            self.w.refresh.start()

    def mousePressEvent(self, e):
        self.press = self.last = e.position()
        self.grabbed = e.button() == Qt.LeftButton and self.w.arranger.grab(e.position())

    def mouseReleaseEvent(self, e):
        if self.grabbed:
            self.grabbed = False
            self.w.arranger.drop()
            return
        if (
            e.button() == Qt.LeftButton
            and (e.position() - self.press).manhattanLength() < 4
        ):
            self.w.cad.select(e.position())

    def mouseMoveEvent(self, e):
        d = e.position() - self.last
        self.last = e.position()
        if self.grabbed:
            self.w.arranger.drag(e.position(), bool(e.modifiers() & Qt.ShiftModifier))
            return
        if self.w.cad.active:
            self.w.cad.drag(d, e.buttons())
        else:
            self.az, self.el = orbit(self.az, self.el, d.x(), d.y())
            self.w.cad.aim()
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

        self.build = build_info.read()
        self.history = QUndoStack(self)
        self.history.setUndoLimit(120)
        self.setWindowTitle(f"Robot Arm Studio {__version__} ({self.build.short})   /   Symulator offline")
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
        self.commands = Actions(self, self.guard)
        self.actions = self.commands.menu("Studio")
        self.panels = self.commands.menu("Panele")
        self.icons = {}
        self.panels.addAction(self.bar.toggleViewAction())
        self.commands.add("layout.reset", "Przywróć układ", lambda: self.layouts.reset(), self.panels)
        self.commands.add("layout.timing", "Czas pozycji…", self.timing, self.panels)
        for name, title, key, fn in [
            ("app.start", "Start", "Ctrl+H", self.welcome),
            ("project.open", "Otwórz", "Ctrl+O", self.open),
            ("project.save", "Zapisz", "Ctrl+S", self.save),
            ("edit.undo", "Cofnij", "Ctrl+Z", lambda: self.traverse(False)),
            ("edit.redo", "Ponów", "Ctrl+Y", lambda: self.traverse(True)),
            ("app.stop", "Stop", "Esc", self.stop),
            ("app.theme", "Motyw", "Ctrl+T", lambda: self.theme(not self.dark)),
            (
                "app.fullscreen",
                "Pełny ekran",
                "F11",
                lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen(),
            ),
        ]:
            self.icons[title] = self.commands.add(name, title, fn, self.actions, self.bar, key=key)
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
            lambda item: self.change(self.q, self.rows[self.listing.record(item)])
        )
        self.button(
            self.timeline, "Dodaj pozycję", lambda: self.edit_rows(self.rows + [self.q.copy()])
        ).setObjectName("primary")
        self.button(self.timeline, "Zastąp zaznaczoną", self.replace_row)
        self.button(self.timeline, "Przesuń wyżej", lambda: self.move_row(-1))
        self.button(self.timeline, "Przesuń niżej", lambda: self.move_row(1))
        self.button(self.timeline, "Usuń pozycję", self.remove)
        self.button(
            self.timeline, "Odtwórz", self.play_rows
        )
        self.button(self.timeline, "Nagranie NPY / NPZ", self.replay)
        self.button(self.timeline, "Eksport PNG", self.png)
        install(self)
        self.cad = Viewport(self)
        from .lab import install as install_lab

        install_lab(self)
        from .motion import Motion

        self.motion = Motion(self)
        from .tool_ui import Tooling

        self.tooling = Tooling(self)
        from .vision_ui import install as install_vision

        install_vision(self)
        from .control import Console

        self.console = Console(self)
        add = self.commands.add
        menu = self.commands.menu
        add("console.open", "Bloki i sterowanie", self.open_console, menu("Programowanie"))
        from .flow_ui import Flow

        self.flow = Flow(self)
        from .balance_ui import launch_balance
        from .bench import launch
        from .dynamics_ui import launch_dynamics
        from .festival import launch_show
        from .ik_ui import launch_ik
        from .jenga_ui import launch_tower

        mechanics = menu("Mechanika")
        add("motion.ik", "Rozwiązania IK…", lambda: launch_ik(self), menu("Ruch"))
        add("mechanics.balance", "Statyka i mapa obciążeń…", lambda: launch_balance(self), mechanics)
        add("mechanics.dynamics", "Dynamika sekwencji…", lambda: launch_dynamics(self), mechanics)
        add("mechanics.tower", "Jenga • podajnik i wieża…", lambda: launch_tower(self), mechanics)
        add("show.open", "Dla publiczności…", lambda: launch_show(self), menu("Pokaz"))
        add("bench.open", "Stanowisko serwisowe…", lambda: launch(self), menu("Sprzęt"))
        from .scene_ui import Arranger

        self.arranger = Arranger(self)
        add("app.about", "O programie…", self.about, menu("Pomoc"))
        self.projects = Projects(self)
        self.layouts = Layouts(self)
        self.saved = self.snapshot()
        self.info = QLabel()
        self.statusBar().addPermanentWidget(self.info)
        self.theme(self.settings.value("dark", True, type=bool))
        self.layouts.recall()
        self.pose(self.q)
        self.welcome()

    def about(self):
        box = QMessageBox(QMessageBox.Information, "O programie", "\n".join(self.build.lines(__version__)), parent=self)
        box.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        copy = box.addButton("Kopiuj", QMessageBox.ActionRole)
        box.addButton("Zamknij", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is copy:
            QApplication.clipboard().setText(box.text())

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
                **self.tooling.state(),
                **self.flow.state(),
                format="robotarm",
                version=1,
                pose=self.q,
                rows=self.rows,
                times=self.times,
                delay=self.delay,
                objects=[record(o) for o in self.objects],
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
            old = self.startbox.takeAt(0).widget()
            old.hide()  # usunięcie nastąpi dopiero w pętli zdarzeń
            old.deleteLater()
        self.info.clear()
        self.panels.setEnabled(False)

        def caption(text, style):
            label = QLabel(text)
            label.setObjectName(style)
            self.startbox.addWidget(label)

        caption(f"STUDIO   /   {__version__}     •     {self.build.short}     •     OFFLINE", "kicker")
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

    def play_rows(self):
        self.tooling.check()
        self.play(keyframes(self.cfg, self.q, self.rows, self.times))

    def edit_rows(self, rows, times=None):
        self.stop()
        self.tooling.begin()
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

    def play(self, stream, decorate=None, *, collision=True, objects=None):
        self.stop()
        self.motion.close_review()
        if collision:
            self.motion.clear()
        try:
            approach, frames = prepare(self.cfg, self.q, stream)
            if not frames:
                return 0
            from .checker import CollisionError
            from .planner import Planner

            job = self.motion.job
            objects = self.motion.objects if objects is None else objects
            margin = job.options.get("margin", 0) if job and not collision else 0
            checker = Planner(self.cfg, objects, margin=margin, tooling=True, slack=SLACK)
            last, clock, before = self.q, 0.0, 0.0
            passed = []
            samples = approach + frames if collision else approach + frames[:1]
            from PySide6.QtWidgets import QProgressDialog

            progress = QProgressDialog("Kontrola trasy…", "Anuluj", 0, len(samples), self)
            progress.setWindowModality(Qt.ApplicationModal)
            progress.setMinimumDuration(1000 if len(samples) > 300 else 60000)
            try:
                for i, (q, dt) in enumerate(samples):
                    if i % 20 == 0:
                        progress.setValue(i)
                        if progress.wasCanceled():
                            return 0
                    if not checker.edge(last, q):
                        found = checker.conflict
                        if found is None:
                            raise ValueError(f"Ryzyko kolizji na trasie lub dojeździe • próbka {i + 1}")
                        # Pierwsza próbka to bieżąca pozycja, więc jej odcinek ma zerowy czas.
                        share = found.time / max(checker.duration(last, q), 1e-9) if i else 0.0
                        found = replace(found, index=len(passed), time=clock + before * min(1.0, share))
                        raise CollisionError(
                            f"Ryzyko kolizji na trasie lub dojeździe • {found.text()}",
                            found,
                            [*passed, (list(found.q), found.time, None)],
                            objects,
                        )
                    clock += before
                    passed.append((list(q), clock, None))
                    last, before = q, dt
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
            self.motion.collided(error)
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
            png(p, self.view.frame)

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
        self.layouts.note()
        self.layouts.store()
        # Okna pomocnicze same zatrzymują kamerę, port i obliczenia.
        for dialog in self.findChildren(QDialog):
            dialog.done(QDialog.Rejected)
        stop_all()
        self.stop()
        self.cad.close()
        self.refresh.stop()
        super().closeEvent(e)

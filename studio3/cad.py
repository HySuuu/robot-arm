"""Qt viewport controller. The OpenGL dependency is optional at runtime."""

import sys
from time import perf_counter

import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QInputDialog, QMessageBox


class Viewport:
    def __init__(self, w):
        self.w = w
        self.pending = None
        self.r = None
        self.active = False
        self.was_focused = False
        self.rotator = QTimer(w, interval=0)
        self.rotator.timeout.connect(self.rotate)
        self.menu = w.menuBar().addMenu("3D")
        self.cpu = self.menu.addAction("Wymuś CPU")
        self.cpu.setCheckable(True)
        self.cpu.setChecked("--cpu" in sys.argv or w.settings.value("cpu", False, type=bool))
        self.cpu.toggled.connect(self.toggle)
        self.tools = self.menu.addMenu("Kamera")
        for name in ("Perspektywa", "Izometria", "Przód", "Bok", "Góra"):
            self.tools.addAction(name, lambda checked=False, n=name: self.preset(n))
        self.explode = self.menu.addAction("Rozstrzelony")
        self.explode.setShortcut("E")
        self.explode.setCheckable(True)
        self.explode.toggled.connect(self.spread)
        self.shadow = self.menu.addAction("Cienie kierunkowe")
        self.shadow.setCheckable(True)
        self.shadow.setChecked(True)
        self.shadow.toggled.connect(lambda: self.w.refresh.start())
        self.analysis = self.menu.addMenu("Analiza modelu")
        self.markers = []
        self.section = (0.0, 0.0, 0.0, -1.0)
        self.height = None

        def switch(title, default=False):
            action = self.analysis.addAction(title)
            action.setCheckable(True)
            action.setChecked(default)
            action.toggled.connect(lambda: self.w.refresh.start())
            return action

        self.ao = switch("Okluzja otoczenia (SSAO)", True)
        self.ghost = switch("Przezroczysta zaznaczona część")
        self.heat = switch("Momenty statyczne ogniw")
        self.ruler = switch("Odległość • kliknij dwa punkty")
        self.ruler.toggled.connect(self.reset_marks)
        self.analysis.addAction("Przekrój modelu…", self.clip)
        self.analysis.addAction("Przestrzeń robocza • warstwa Z…", self.layer)
        self.analysis.addAction("Usuń przekrój i filtr Z", self.unclip)
        self.measure = self.menu.addAction("Pomiar FPS • 5 s", self.benchmark)
        self.menu.addAction("Informacje o rendererze", self.details)
        self.error = ""
        self.enable(False)

    def reset_marks(self):
        self.markers.clear()
        self.w.refresh.start()

    def unclip(self):
        self.height = None
        self.section = (0.0, 0.0, 0.0, -1.0)
        self.reset_marks()

    def clip(self):
        axes = ["X ≤", "Y ≤", "Z ≤", "X ≥", "Y ≥", "Z ≥"]
        axis, ok = QInputDialog.getItem(self.w, "Przekrój", "Zachowaj stronę", axes, 0, False)
        if ok:
            value, ok = QInputDialog.getInt(
                self.w, "Przekrój", "Położenie płaszczyzny [mm]", 100, -1200, 1200
            )
            if ok:
                i = axes.index(axis)
                sign = 1 if i < 3 else -1
                self.section = (*list(np.eye(3)[i % 3] * sign), -sign * value)
                self.reset_marks()

    def layer(self):
        z, ok = QInputDialog.getInt(
            self.w, "Przestrzeń robocza", "Środek warstwy Z [mm] • ±10 mm", 100, 0, 800
        )
        if ok:
            self.height = z
            self.explode.setChecked(False)
            self.w.options["cloud"].setChecked(True)
            self.w.refresh.start()

    def camera_state(self):
        view = self.w.view
        gl = self.pending or [-58, 24, False, 690, 100.0, 0.0, 122.0]
        if self.r:
            c = self.r.camera
            gl = [c.az, c.el, c.ortho, c.span, *c.center.tolist()]
        return [view.az, view.el, view.zoom, *gl, self.explode.isChecked(), self.shadow.isChecked()]

    def restore_camera(self, state):
        self.unclip()
        if self.r:
            self.r.selected = None
        view = self.w.view
        view.az, view.el, view.zoom = state[:3]
        self.explode.setChecked(state[-2])
        self.shadow.setChecked(state[-1])
        self.was_focused = False
        self.pending = state[3:-2]
        self.apply_camera()

    def apply_camera(self):
        if self.r and self.pending:
            c = self.r.camera
            c.az, c.el, c.ortho, c.span, *center = self.pending
            c.center = np.array(center, dtype=float)
            self.pending = None

    def enable(self, active):
        self.active = active
        for a in (self.tools, self.explode, self.shadow, self.analysis, self.measure):
            a.setEnabled(active)

    def details(self):
        device = self.r.device if self.active else self.error or "CPU / OpenCV"
        QMessageBox.information(self.w, "Renderer", device)

    def toggle(self, checked):
        self.w.settings.setValue("cpu", checked)
        if checked:
            self.shutdown()
        self.w.refresh.start()

    def shutdown(self):
        self.rotator.stop()
        self.enable(False)
        if self.r:
            self.r.close()
            self.r = None

    def preset(self, name):
        if self.active:
            self.w.options["focus"].setChecked(False)
            self.r.camera.set(name)
            self.spread(self.explode.isChecked())

    def spread(self, on):
        if not self.r:
            return
        c = self.r.camera
        c.center = np.array([245.0, 0.0, 235.0]) if on else np.array([100.0, 0.0, 122.0])
        c.span = 1170 if on else 690
        self.w.refresh.start()

    def benchmark(self):
        if not self.active:
            return
        self.w.stop()
        self.start = perf_counter()
        self.frames = 0
        self.initial = self.r.camera.az
        self.rotator.start()

    def rotate(self):
        if not self.active or not self.w.stack.currentIndex():
            self.rotator.stop()
            return
        elapsed = perf_counter() - self.start
        self.r.camera.az = self.initial + 72 * elapsed
        self.w.draw()
        self.frames += 1
        if elapsed >= 5 and self.active:
            self.rotator.stop()
            self.r.camera.az = self.initial
            x, y = self.r.fbo.size
            self.w.statusBar().showMessage(
                f"{self.frames / (perf_counter() - self.start):.1f} FPS  •  {x}×{y}  •  {self.r.device}",
                15000,
            )
            self.w.refresh.start()

    def draw(self, flags):
        if self.cpu.isChecked() or not flags["stl"]:
            self.enable(False)
            return False
        try:
            if not self.r:
                from .renderer import Renderer

                self.r = Renderer()
                self.spread(self.explode.isChecked())
                self.apply_camera()
            r = self.r
            r.explode = self.explode.isChecked()
            r.shadows = self.shadow.isChecked()
            r.ao = self.ao.isChecked()
            r.ghost = self.ghost.isChecked()
            r.heat = self.heat.isChecked()
            r.cut = self.section
            r.slice_z = self.height
            r.scene(self.w.q, self.w.cfg, flags, self.w.motion.objects, self.w.motion)
            if getattr(self, "last_scene", None) != (r.key, self.section):
                self.markers.clear()
                self.last_scene = (r.key, self.section)
            focus = flags["focus"] and not r.explode
            if self.was_focused and not focus:
                self.spread(r.explode)
            self.was_focused = focus
            if focus:
                r.camera.center = r.tip.copy()
                r.camera.span = 265
            view = self.w.view
            scale = min(view.devicePixelRatioF(), 2048 / max(view.width(), view.height()))
            w, h = max(1, round(view.width() * scale)), max(1, round(view.height() * scale))
            raw = r.draw(w, h)
            # Flip from OpenGL coordinates and strip object IDs before displaying.
            pixels = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1].copy()
            pixels[:, :, 3] = 255
            image = QImage(pixels.data, w, h, 4 * w, QImage.Format_RGBX8888)
            painter = QPainter(image)
            try:
                painter.scale(scale, scale)
                self.overlay(painter, view.width(), view.height())
            finally:
                painter.end()
            view.frame = QPixmap.fromImage(image)
            view.frame.setDevicePixelRatio(scale)
            view.setPixmap(view.frame)
            view.setToolTip("LPM • obrót lub wybór    PPM • przesunięcie    Kółko • zoom")
            self.enable(True)
            return True
        except Exception as exc:  # noqa: BLE001 - drivers and glcontext expose backend-specific exceptions
            self.error = str(exc)
            self.shutdown()
            self.cpu.blockSignals(True)
            self.cpu.setChecked(True)
            self.cpu.blockSignals(False)
            self.w.failed.emit("OpenGL → CPU  " + self.error)
            return False

    def overlay(self, p, w, h):
        from .renderer import finish

        r = self.r
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#69ecd4"))
        name = r.selected
        text = (
            f"{name}   /   {finish(name)}"
            if name
            else ("Złożenie rozstrzelone" if r.explode else "OpenGL   /   STL")
        )
        p.drawText(14, 22, text)
        if not r.explode and self.w.motion.label:
            p.drawText(14, 43, self.w.motion.label)
            if self.w.motion.phase:
                p.drawText(14, 64, self.w.motion.phase)
            if self.w.motion.cloud is not None:
                for i, (text, color) in enumerate(
                    [("0 kgf·cm", "#43e5b4"), ("10", "#ffd552"), ("≥20", "#ff6060"), ("Kolizja", "#8997ad")]
                ):
                    p.setPen(QColor(color))
                    p.drawText(14 + i * 84, 64, text)
        if r.warning:
            p.setPen(QColor("#ffa477"))
            p.drawText(14, h - 12, r.warning)
        notes = []
        if r.loads is not None:
            notes.append(
                "Statyka • kgf·cm   "
                + "   ".join(f"{n} {v:.2f}" for n, v in zip(("Bark", "Łokieć", "Nadgarstek"), r.loads))
            )
        if any(self.section[:3]):
            axis = int(np.argmax(np.abs(self.section[:3])))
            sign = self.section[axis]
            notes.append(f"Przekrój {'XYZ'[axis]} {'≤' if sign > 0 else '≥'} {-self.section[3] / sign:g} mm")
        if not r.explode and (self.w.options["cloud"].isChecked() or self.w.motion.cloud is not None):
            layer = "pełny zakres" if self.height is None else f"Z = {self.height} ± 10 mm"
            title = (
                "Mapa planera"
                if self.w.motion.cloud is not None
                else "Zasięg geometryczny • bez kontroli kolizji"
            )
            notes.append(f"{title}   /   {layer}   /   {r.points} próbek")
        if self.ruler.isChecked():
            points = []
            for mark in self.markers:
                v = r.vp @ np.append(mark, 1)
                if v[3] > 0:
                    points.append(QPointF((1 + v[0] / v[3]) * w / 2, (1 - v[1] / v[3]) * h / 2))
            p.setPen(QColor("#ffce60"))
            for point in points:
                p.drawEllipse(point, 5.0, 5.0)
            if len(points) == 2:
                p.drawLine(*points)
            if len(self.markers) == 2:
                delta = self.markers[1] - self.markers[0]
                notes.append(
                    f"{np.linalg.norm(delta):.2f} mm    ΔXYZ  {delta[0]:+.1f}  {delta[1]:+.1f}  {delta[2]:+.1f} mm"
                )
            else:
                notes.append("Wskaż " + ("drugi" if self.markers else "pierwszy") + " punkt na powierzchni")
        for i, note in enumerate(reversed(notes)):
            y = h - 36 - i * 23
            p.fillRect(10, y - 15, p.fontMetrics().horizontalAdvance(note) + 12, 21, QColor("#112232"))
            p.setPen(QColor("#f5d28b"))
            p.drawText(16, y, note)
        groups = [[], []]
        for key, xyz in r.labels.items():
            pos = r.vp @ np.append(xyz, 1)
            if pos[3] <= 0:
                continue
            x, y = pos[:2] / pos[3]
            groups[int(x > 0)].append(((1 - y) * h / 2, (x + 1) * w / 2, key))
        for side, items in enumerate(groups):
            for i, (y, x, key) in enumerate(sorted(items)):
                label = key.replace("_", " ")
                for a, b in (
                    ("ramie", "ramię"),
                    ("zebatka", "zębatka"),
                    ("szczeka", "szczęka"),
                    ("pokretlo", "pokrętło"),
                ):
                    label = label.replace(a, b)
                label = label[0].upper() + label[1:]
                width = p.fontMetrics().horizontalAdvance(label)
                top = 32 + (h - 62) * (i + 0.5) / len(items)
                left = w - width - 10 if side else 10
                p.setPen(QColor("#7fa1ac"))
                p.drawLine(QPointF(x, y), QPointF(left - 4 if side else left + width + 4, top))
                p.fillRect(int(left) - 3, int(top) - 9, width + 6, 18, QColor("#12202d"))
                p.setPen(QColor("#ffb459" if key == name else "#ddedf5"))
                p.drawText(int(left), int(top) + 4, label)

    def drag(self, d, buttons):
        c = self.r.camera
        if buttons & (Qt.RightButton | Qt.MiddleButton):
            c.center += (
                (-d.x() * c.basis()[0] + d.y() * c.basis()[1])
                * c.span
                / min(self.w.view.width(), self.w.view.height())
            )
        else:
            c.az -= d.x() * 0.4
            c.el = float(np.clip(c.el + d.y() * 0.4, -90, 90))

    def select(self, pos):
        w, h = self.r.fbo.size
        x, y = int(pos.x() * w / self.w.view.width()), int(pos.y() * h / self.w.view.height())
        if self.ruler.isChecked():
            point = self.r.surface(x, y)
            if point is None or len(self.markers) == 2:
                self.markers.clear()
            if point is not None:
                self.markers.append(point)
        else:
            self.r.pick(x, y)
        self.w.refresh.start()

"""Układ okna głównego: gotowe układy dla zadań, pamięć dla zestawu monitorów i reset.

Dotyka tylko kluczy KEYS w QSettings. Projekt, profile, narzędzie i kalibracja są poza tym modułem.
"""

from hashlib import sha256

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDockWidget, QInputDialog

from .screens import rescue, signature

KEYS = ("geometry", "layout", "monitors")
LIMIT = 8  # tyle zestawów monitorów pamięta program
# Widoczne panele i szerokość każdego z nich
PRESETS = {
    "Sterowanie ręczne": {"Osie": 260},
    "Edycja sekwencji": {"Sekwencja": 320},
    "Podgląd 3D": {},
    "Wszystkie panele": {"Osie": 190, "Sekwencja": 255},
}


class Layouts(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.settings = w.settings
        self.default = w.saveState()
        self.key = signature(QApplication.screens())
        self.last = None
        self.menu = w.panels.addMenu("Układ")
        for name in PRESETS:
            w.commands.add(f"layout.{name}", name, lambda n=name: self.apply(n), self.menu)
        self.own = self.menu.addSeparator()
        w.commands.add("layout.save", "Zapisz jako własny…", self.save, self.menu)
        w.commands.add("layout.remove", "Usuń własny…", self.remove, self.menu)
        self.items = []
        self.fill()
        # Ruch okna daje serię zdarzeń, a zmiana monitorów serię sygnałów.
        self.moved = QTimer(self, singleShot=True, interval=400)
        self.moved.timeout.connect(self.note)
        self.changed = QTimer(self, singleShot=True, interval=300)
        self.changed.timeout.connect(self.switch)
        app = QApplication.instance()
        app.screenAdded.connect(self.watch)
        app.screenRemoved.connect(self.changed.start)
        for s in app.screens():
            self.watch(s, False)
        w.installEventFilter(self)

    def watch(self, screen, fresh=True):
        screen.geometryChanged.connect(self.changed.start)
        screen.availableGeometryChanged.connect(self.changed.start)
        if fresh:
            self.changed.start()

    def eventFilter(self, _, event):
        if event.type() in (QEvent.Move, QEvent.Resize):
            self.moved.start()
        return False

    def docks(self):
        return self.w.findChildren(QDockWidget)

    # Zestawy monitorów

    def note(self):
        """Zapamiętuje położenie, dopóki zestaw monitorów jest ten sam. System może już przesuwać okna."""
        if signature(QApplication.screens()) == self.key:
            self.last = self.w.saveGeometry()

    def known(self):
        rows = self.settings.value("monitors/order", [], type=list)
        return [str(r) for r in rows if r]

    @staticmethod
    def slot(key):
        return "monitors/" + sha256(key.encode()).hexdigest()[:12]

    def store(self):
        """Zapisuje układ dla bieżącego zestawu i jako ostatni używany."""
        state = self.w.saveState() if self.w.stack.currentIndex() else self.w.layout_state
        slot = self.slot(self.key)
        for name, value in (("geometry", self.last or self.w.saveGeometry()), ("layout", state)):
            if value:
                self.settings.setValue(name, value)
                self.settings.setValue(f"{slot}/{name}", value)
        order = [slot] + [s for s in self.known() if s != slot]
        for old in order[LIMIT:]:
            self.settings.remove(old)
        self.settings.setValue("monitors/order", order[:LIMIT])

    def recall(self):
        """Przywraca układ tego zestawu monitorów, a dla nowego ostatni używany."""
        slot = self.slot(self.key)
        for prefix in (slot + "/", ""):
            geometry = self.settings.value(prefix + "geometry")
            if isinstance(geometry, QByteArray) and self.w.restoreGeometry(geometry):
                break
        state = self.settings.value(slot + "/layout", self.settings.value("layout"))
        self.w.layout_state = state if isinstance(state, QByteArray) else None
        if self.w.stack.currentIndex() and self.w.layout_state:
            self.w.restoreState(self.w.layout_state)
        self.rescue()

    def switch(self):
        """Po podłączeniu, odłączeniu albo zmianie skali monitora."""
        key = signature(QApplication.screens())
        if not key:
            return  # przy uśpieniu Windows może chwilowo nie mieć żadnego ekranu
        if key != self.key:
            self.store()
            self.key, self.last = key, None
            if self.slot(key) in self.known():
                self.recall()
        self.rescue()

    def rescue(self):
        """Główne okno, odpięte panele i otwarte okna pomocnicze wracają na widoczny ekran."""
        windows = [self.w, *(d for d in self.docks() if d.isFloating())]
        windows += [d for d in self.w.findChildren(QObject) if d.isWidgetType() and d.isWindow() and d.isVisible()]
        for window in dict.fromkeys(windows):
            if window.windowType() not in (Qt.Popup, Qt.ToolTip):
                rescue(window)

    # Układy dla zadań

    def apply(self, name):
        sizes = PRESETS[name]
        self.w.enter()
        self.w.restoreState(self.default)
        self.w.bar.show()
        for d in self.docks():
            d.setVisible(d.objectName() in sizes)
        shown = [d for d in self.docks() if d.objectName() in sizes]
        if shown:
            self.w.resizeDocks(shown, [sizes[d.objectName()] for d in shown], Qt.Horizontal)
        self.w.refresh.start()

    def names(self):
        self.settings.beginGroup("layouts")
        names = self.settings.childKeys()
        self.settings.endGroup()
        return sorted(names)

    def fill(self):
        for a in self.items:
            self.menu.removeAction(a)
            a.deleteLater()
        self.items = []
        for name in self.names():
            action = self.menu.addAction(name)
            self.menu.insertAction(self.own, action)
            action.triggered.connect(lambda _=False, n=name: self.w.guard(lambda: self.load(n)))
            self.items.append(action)
        self.w.commands["layout.remove"].setEnabled(bool(self.items))

    def save(self):
        name, ok = QInputDialog.getText(self.w, "Własny układ", "Nazwa")
        if ok:
            self.write(name)

    def write(self, name):
        name = name.strip()
        if not 0 < len(name) <= 40 or any(c in "/\\" for c in name) or name in PRESETS:
            raise ValueError("Podaj inną nazwę układu, do 40 znaków i bez ukośników")
        self.settings.setValue("layouts/" + name, self.w.saveState())
        self.fill()

    def load(self, name):
        state = self.settings.value("layouts/" + name)
        self.w.enter()
        if not isinstance(state, QByteArray) or not self.w.restoreState(state):
            raise ValueError(f"Nie można odczytać układu {name}")
        self.rescue()

    def remove(self):
        name, ok = QInputDialog.getItem(self.w, "Usuń układ", "Własny układ", self.names(), 0, False)
        if ok:
            self.settings.remove("layouts/" + name)
            self.fill()

    def reset(self):
        """Układ fabryczny na bieżącym ekranie. Własne układy, projekt i ustawienia robota zostają."""
        for key in KEYS:
            self.settings.remove(key)
        self.w.layout_state = None
        if self.w.isMaximized() or self.w.isFullScreen():
            self.w.showNormal()
        area = self.w.screen().availableGeometry()
        self.w.resize(area.size() * 0.86)
        self.w.move(area.center() - self.w.rect().center())
        self.last = None
        self.w.restoreState(self.default)
        self.w.bar.show()
        sizes = PRESETS["Wszystkie panele"]
        for d in self.docks():
            d.show()
        self.w.resizeDocks(self.docks(), [sizes[d.objectName()] for d in self.docks()], Qt.Horizontal)
        self.rescue()

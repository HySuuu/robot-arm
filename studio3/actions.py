"""Rejestr akcji okna. Ta sama QAction trafia do menu i na paski."""

from PySide6.QtGui import QAction, QKeySequence, QUndoCommand


class Edit(QUndoCommand):
    def __init__(self, fn, a, b):
        super().__init__("Zmiana")
        self.fn, self.a, self.b = fn, a, b

    def undo(self):
        self.fn(self.a)

    def redo(self):
        self.fn(self.b)


class Actions:
    def __init__(self, window, guard):
        self.window = window
        self.guard = guard  # wykonuje funkcję i pokazuje jej błąd
        self.items = {}
        self.menus = {}

    def __getitem__(self, name):
        return self.items[name]

    def menu(self, title):
        """Menu główne o tej nazwie, wspólne dla wszystkich modułów."""
        if title not in self.menus:
            self.menus[title] = self.window.menuBar().addMenu(title)
        return self.menus[title]

    def add(self, name, title, fn=None, *places, key=None, checked=None, toggled=None):
        """Tworzy akcję name i umieszcza ją w places. checked robi z niej przełącznik."""
        if name in self.items:
            raise ValueError(f"Akcja {name} już istnieje")
        if key and any(QKeySequence(key) == a.shortcut() for a in self.items.values()):
            raise ValueError(f"Skrót {key} jest zajęty")
        action = QAction(title, self.window)
        action.setObjectName(name)
        if key:
            action.setShortcut(key)
        if checked is not None:
            action.setCheckable(True)
            action.setChecked(checked)
        if fn is not None:
            action.triggered.connect(lambda _=False: self.guard(fn))
        if toggled is not None:
            action.toggled.connect(toggled)
        self.items[name] = action
        self.place(name, *places)
        return action

    def place(self, name, *places):
        for place in places:
            place.addAction(self.items[name])

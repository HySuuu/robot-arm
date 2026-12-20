"""Test okna Tk na pulpicie lub w Xvfb, bez otwierania USB i kamery."""

import tkinter as tk
from types import SimpleNamespace

from host.studio import Studio
from host.ui.servo_panel import open_panel


def main():
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda _, exc, tb: errors.append(exc)
    try:
        app = Studio(root)
        root.update()
        assert app.stl.get() and app.image.shape == (640, 860, 3)
        profile = open_panel(app.live)
        root.update()
        assert profile.winfo_exists()
        profile.destroy()
        app.step()
        assert 0 < app.progress.get() < 1
        app.seek(SimpleNamespace(x=50, widget=SimpleNamespace(winfo_width=lambda: 100)))
        assert 0.49 < app.progress.get() < 0.52
        app.cloud.set(True)
        app.scale(1.2)
        app.tabs.select(2)
        root.update()
        app.show.add()
        app.show.add()
        app.show.start()
        assert app.show.timer is not None
        app.show.start(75)
        assert app.prop is not None and app.stl.get()
        app.tabs.select(1)
        root.update()
        assert app.live.session is None
        assert app.prop is None and app.show.timer is None
        app.tabs.select(3)
        root.update()
        app.scene.add()
        assert len(app.objects) == 1
        app.scene.listbox.selection_set(0)
        app.scene.remove()
        assert not app.objects
        app.tabs.select(4)
        root.update()
        app.program.guard.set(False)
        app.program.run()
        assert app.program.timer is not None
        app.stop_all()
        assert app.program.timer is None
        app.tabs.select(5)
        root.update()
        assert app.data.history.rows
        app.theme()
        app.theme()
        app.tabs.select(6)
        root.update()
        app.festival.demo()
        assert app.festival.timer is not None and app.prop is not None
        app.stop_all()
        assert app.festival.timer is None and app.prop is None
        app.tabs.select(0)
        app.reset()
        root.update()
        if errors:
            raise errors[0]
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

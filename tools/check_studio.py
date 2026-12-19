"""Test okna Tk na pulpicie lub w Xvfb, bez otwierania USB i kamery."""

import tkinter as tk
from types import SimpleNamespace

from host.studio import Studio


def main():
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda _, exc, tb: errors.append(exc)
    try:
        app = Studio(root)
        root.update()
        assert app.stl.get() and app.image.shape == (640, 860, 3)
        app.step()
        assert 0 < app.progress.get() < 1
        app.seek(SimpleNamespace(x=50, widget=SimpleNamespace(winfo_width=lambda: 100)))
        assert 0.49 < app.progress.get() < 0.52
        app.cloud.set(True)
        app.scale(1.2)
        app.tabs.select(1)
        root.update()
        assert app.live.session is None
        app.tabs.select(0)
        app.reset()
        root.update()
        if errors:
            raise errors[0]
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

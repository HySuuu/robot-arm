"""Punkt wejścia pakietu Windows."""
import sys
import tkinter as tk

from host.studio import Studio
from tools.check_studio import main

if __name__ == "__main__":
    if "--check" in sys.argv:
        main()
    else:
        root = tk.Tk()
        app = Studio(root)
        if "--festival" in sys.argv:
            app.start_festival()
        root.mainloop()

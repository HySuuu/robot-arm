import sys

from PySide6.QtWidgets import QApplication

from .window import Studio

app = QApplication(sys.argv)
app.setStyle("Fusion")
window = Studio()
window.show()
app.exec()

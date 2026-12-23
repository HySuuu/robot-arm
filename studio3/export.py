"""Zapis plików. Plik docelowy zmienia się dopiero po pełnym zapisie."""

from PySide6.QtCore import QBuffer, QIODevice, QSaveFile, Qt
from PySide6.QtWidgets import QProgressDialog


class Cancelled(InterruptedError):
    """Użytkownik przerwał zapis. Poprzedni plik pozostał bez zmian."""


def write(path, chunks, cancel=lambda: False):
    """Zapisuje kolejne porcje bajtów. Błąd lub anulowanie usuwa plik tymczasowy."""
    file = QSaveFile(str(path))
    if not file.open(QIODevice.WriteOnly):
        raise OSError(file.errorString())
    done = False
    try:
        for chunk in chunks:
            if cancel():
                raise Cancelled("Anulowano zapis")
            if file.write(chunk) != len(chunk):
                raise OSError(file.errorString())
        if cancel():
            raise Cancelled("Anulowano zapis")
        done = True
    finally:
        if not done:
            file.cancelWriting()
            file.commit()  # po cancelWriting usuwa plik tymczasowy
    if not file.commit():
        raise OSError(file.errorString())


def table_chunks(header, table, size=500):
    """CSV ze średnikiem w porcjach po size wierszy."""
    yield (header + "\n").encode()
    line = ";".join(["%.6f"] * table.shape[1]) + "\n"
    for i in range(0, len(table), size):
        yield "".join(line % tuple(row) for row in table[i : i + size]).encode()


def write_with_progress(parent, path, chunks, count):
    """Zapis z oknem postępu. Krótki eksport kończy się, zanim okno się pokaże."""
    dialog = QProgressDialog("Zapisywanie…", "Anuluj", 0, count, parent)
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setMinimumDuration(500)
    dialog.setAutoReset(False)  # setValue(count) nie może skasować informacji o anulowaniu

    def counted():
        for i, chunk in enumerate(chunks, 1):
            yield chunk
            dialog.setValue(min(i, count))

    try:
        write(path, counted(), dialog.wasCanceled)
    finally:
        dialog.close()
        dialog.deleteLater()


def png(path, pixmap):
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if pixmap is None or not pixmap.save(buffer, "PNG"):
        raise OSError("Błąd zapisu PNG")
    write(path, [bytes(buffer.data())])

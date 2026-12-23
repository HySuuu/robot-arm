"""Dziennik komunikacji w JSONL. Błąd zapisu nie przerywa sterowania."""

from datetime import datetime
import json
import logging
from pathlib import Path
import time


class Journal:
    """Jeden wiersz JSON na zdarzenie. Po przekroczeniu limitu zostaje jedna starsza kopia."""

    def __init__(self, path, *, limit=5_000_000):
        self.path = Path(path)
        self.limit = limit
        self._stream = self.path.open("a", encoding="utf-8")

    def write(self, event, **fields):
        if self._stream is None:
            return
        row = dict(
            czas=datetime.now().astimezone().isoformat(timespec="milliseconds"),
            t=round(time.monotonic(), 4),
            zdarzenie=event,
            **fields,
        )
        try:
            if self._stream.tell() > self.limit:
                self._stream.close()
                self.path.replace(self.path.with_name(self.path.name + ".1"))
                self._stream = self.path.open("a", encoding="utf-8")
            self._stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            self._stream.flush()
        except (OSError, ValueError) as exc:
            logging.warning("Dziennik komunikacji przerwany: %s", exc)
            self._stream = None

    def close(self):
        if self._stream is not None:
            self._stream.close()
            self._stream = None

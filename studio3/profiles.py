"""Profile obiektywu i maty: wczytanie, zapis i kalibracja bez okna."""

import json
import os
from pathlib import Path
import tempfile

from .codes import Code
from .faults import Fault
from .lens import Board, solve
from .vision import Profile, calibrate, image_file

LIMIT = 1_000_000


class LensProfiles:
    def load(self, path, frame):
        """Profil musi pasować do kadru. Błędny plik nie zmienia bieżącego profilu."""
        path = Path(path)
        if path.stat().st_size > LIMIT:
            raise Fault(Code.PROFILE_INVALID)
        try:
            return Profile.loads(path.read_text(encoding="utf-8"), frame)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
            raise Fault(Code.PROFILE_INVALID) from None

    def save(self, path, profile, frame):
        """Sprawdza profil i podmienia plik dopiero po pełnym zapisie."""
        text = profile.dumps()
        Profile.loads(text, frame)
        path = Path(path)
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, path)
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise

    def calibrate(self, paths, cancel=lambda: False):
        """Zwraca (profil, błąd RMS w px). Rodzaj planszy rozpoznaje na pierwszym zdjęciu."""

        def photos():
            for path in paths:
                if cancel():
                    raise InterruptedError
                yield image_file(path)

        if paths and len(Board().find(image_file(paths[0]))[0]) >= 4:
            result = solve((Path(path).name, image) for path, image in zip(paths, photos()))
            return result.profile(), result.rms
        return calibrate(photos())

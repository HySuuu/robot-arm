"""Zapis i walidacja nagrań dłoni NPY i NPZ."""

from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from zipfile import BadZipFile
import zlib

import numpy as np


def _unique_path(path: Path) -> Path:
    """Zwraca ``path`` albo – jeśli plik istnieje – wariant z datą i godziną w nazwie."""
    if not path.exists():
        return path
    stamp = time.strftime("%Y%m%d_%H%M%S")
    candidate = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{stamp}_{n}{path.suffix}")
        n += 1
    return candidate


def save_recorded_landmarks(
    frames: list[np.ndarray],
    out_path: Path,
    *,
    overwrite: bool = True,
    times: list[float] | None = None,
    gaps: list[bool] | None = None,
) -> Path | None:
    """Zapisuje klatki do .npy/.npz. Przy ``overwrite=False`` nie nadpisuje istniejącego pliku."""
    if not frames:
        print("[REC] Brak nagranych klatek z dłonią — nic nie zapisano.")
        return None
    out_path = Path(out_path)
    if not overwrite:
        out_path = _unique_path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.stack(frames, axis=0).astype(np.float32)
    if out_path.suffix == ".npz":
        stamps = np.asarray(times, dtype=float)
        _check_times(stamps, len(arr))
        missing = np.zeros(len(arr), dtype=bool) if gaps is None else np.asarray(gaps, dtype=bool)
        if missing.shape != (len(arr),):
            raise ValueError("Niepoprawna liczba oznaczeń przerw.")
    with NamedTemporaryFile(dir=out_path.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        with temp.open("wb") as stream:
            if out_path.suffix == ".npz":
                np.savez(stream, frames=arr, times=stamps, gaps=missing)
            else:
                np.save(stream, arr)
        if overwrite:
            temp.replace(out_path)
        else:
            # Rezerwacja nazwy także na nośnikach bez dowiązań twardych.
            out_path.touch(exist_ok=False)
            try:
                temp.replace(out_path)
            except OSError:
                out_path.unlink(missing_ok=True)
                raise
    finally:
        temp.unlink(missing_ok=True)
    print(f"[REC] Zapisano {arr.shape[0]} klatek do {out_path} (kształt {arr.shape}).")
    return out_path


def load_recorded_landmarks(path: str | Path) -> np.ndarray:
    """Wczytuje nagrane punkty dłoni z pliku .npy/.npz o kształcie ``(N, 21, 3)``."""
    in_path = Path(path)
    return read_recording(in_path)[0]


def _check_times(stamps, count):
    if (
        stamps.shape != (count,)
        or not np.isfinite(stamps).all()
        or stamps[0] < 0
        or np.any(np.diff(stamps) < 0)
    ):
        raise ValueError("Niepoprawne czasy nagrania.")


def read_recording(in_path):
    try:
        return _read(in_path)
    except (BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError(f"Uszkodzone nagranie: {in_path}") from exc


def _read(in_path):
    data = np.load(in_path, allow_pickle=False)
    stamps = None
    gaps = None
    if isinstance(data, np.lib.npyio.NpzFile):
        with data:
            if not {"frames", "times"}.issubset(data.files):
                raise ValueError("Brak frames lub times w nagraniu.")
            arr = data["frames"]
            stamps = data["times"].astype(float)
            if "gaps" in data:
                gaps = data["gaps"].astype(bool)
    else:
        arr = data
    if arr.ndim != 3 or arr.shape[1:] != (21, 3) or arr.shape[0] == 0:
        raise ValueError(
            f"Nieprawidłowy kształt pliku {in_path}: {arr.shape} (oczekiwano (N, 21, 3), N > 0)."
        )
    if stamps is not None:
        _check_times(stamps, len(arr))
    arr = arr.astype(np.float32, copy=False)
    if not np.isfinite(arr).all():
        raise ValueError("Nieprawidłowe punkty dłoni.")
    if gaps is not None and gaps.shape != (len(arr),):
        raise ValueError("Niepoprawna liczba oznaczeń przerw.")
    return arr, stamps, gaps


class RecordingBuffer:
    """Bufor jednej sesji kamery. Każda część ma własną oś czasu."""

    MAX_FRAMES = 9000

    def __init__(self, path: Path, start: float):
        self.path = path
        self.start = start
        self.frames: list[np.ndarray] = []
        self.times: list[float] = []
        self.gaps: list[bool] = []

    def append(self, points: np.ndarray, now: float, missing: bool) -> None:
        if len(self.frames) >= self.MAX_FRAMES:
            self.save()
            self.start = now
        self.frames.append(points.copy())
        self.times.append(now - self.start)
        self.gaps.append(missing)

    def save(self) -> Path | None:
        saved = save_recorded_landmarks(
            self.frames, self.path, overwrite=False, times=self.times, gaps=self.gaps
        )
        self.frames.clear()
        self.times.clear()
        self.gaps.clear()
        return saved

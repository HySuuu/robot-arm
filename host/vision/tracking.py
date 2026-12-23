"""Wybór dłoni i mapowanie nadgarstka do obszaru roboczego kamery."""
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np


def zone(cfg):
    return np.array([sorted(cfg.mapping.base_x.src), sorted(cfg.mapping.shoulder_y.src)]).T


def validate(points):
    bounds = np.asarray(points, dtype=float)
    if (bounds.shape != (2, 2) or not np.isfinite(bounds).all()
            or np.any(bounds < 0) or np.any(bounds > 1)
            or np.any(bounds[1] - bounds[0] < 0.15)):
        raise ValueError("Podaj lewy górny i prawy dolny punkt, rozmiar minimum 15% kadru.")
    return bounds


SIDES = ("left", "right")


@dataclass(frozen=True)
class Operator:
    """Profil osoby: zakres ruchu XY i dominująca dłoń. Starsze profile mają sam zakres."""

    zone: np.ndarray
    hand: str | None = None


def load_operator(path: Path) -> Operator:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return Operator(validate(data))
        if set(data) != {"version", "hand", "zone"} or data["version"] != 1 or data["hand"] not in SIDES:
            raise ValueError("Wymagane pola version, hand i zone.")
        return Operator(validate(data["zone"]), data["hand"])
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Niepoprawny profil {path}") from exc


def load_profile(path: Path):
    return load_operator(path).zone


def save_profile(path, corners, hand=None):
    """Zapisuje nowy profil. Z podaną dłonią używa formatu z polem hand."""
    bounds = validate(corners).tolist()
    if hand is not None and hand not in SIDES:
        raise ValueError("Dłoń: left albo right.")
    with path.open("x", encoding="utf-8") as file:
        json.dump(bounds if hand is None else dict(version=1, hand=hand, zone=bounds), file)


class HandIds:
    """Stałe numery najwyżej dwóch dłoni. Przypisanie wybiera najmniejszą sumę przesunięć punktów."""

    GATE = 0.2  # większe przesunięcie między klatkami oznacza inną dłoń
    TIE = 0.02  # mniejsza różnica kosztów nie rozstrzyga, która dłoń jest która

    def __init__(self, timeout):
        self.timeout = timeout
        self.tracks = {}  # numer → (punkty XY, czas)
        self.count = 0
        self.unsure = False  # dłonie nałożyły się i numerów nie da się ustalić z położenia

    def update(self, hands, now):
        """Numery dłoni w kolejności wejścia."""
        self.tracks = {k: t for k, t in self.tracks.items() if now - t[1] < self.timeout}
        known = list(self.tracks)
        cost = {(i, k): float(np.median(np.linalg.norm(h[:, :2] - self.tracks[k][0], axis=1)))
                for i, h in enumerate(hands) for k in known}  # fmt: skip
        self.unsure = False
        ids = [None] * len(hands)
        if len(hands) == 2 and len(known) == 2:
            straight = cost[0, known[0]] + cost[1, known[1]]
            crossed = cost[0, known[1]] + cost[1, known[0]]
            self.unsure = abs(straight - crossed) < self.TIE
            pairs = [(0, known[0]), (1, known[1])] if straight <= crossed else [(0, known[1]), (1, known[0])]
        else:
            pairs, free = [], set(known)
            for i, k in sorted(cost, key=cost.__getitem__):
                if k in free and i not in (p[0] for p in pairs):
                    pairs.append((i, k))
                    free.discard(k)
        for i, k in pairs:
            if cost[i, k] <= self.GATE:
                ids[i] = k
        for i, hand in enumerate(hands):
            if ids[i] is None:
                self.count += 1
                ids[i] = self.count
            self.tracks[ids[i]] = hand[:, :2].copy(), now
        return ids


class HandTracker:
    """Blokada strony dłoni i ciągłości pozycji. Nie rozpoznaje tożsamości osoby."""

    def __init__(self, hand, mirrored, timeout):
        self.side = None if hand == "auto" else hand
        self.ids = HandIds(timeout)
        self.main = None  # numer dłoni, która steruje
        self.mirrored = mirrored
        self.timeout = timeout
        self.previous = None
        self.last = None
        self.count = 0
        self.message = ""
        self.candidate = None

    def switch(self, hand):
        """Zmienia dłoń operatora. Śledzenie zaczyna się od nowa, więc pierwsze klatki nie dają pozycji."""
        self.side = None if hand == "auto" else hand
        self.ids = HandIds(self.timeout)
        self.main = self.previous = self.last = self.candidate = None
        self.count = 0

    def select(self, result, now):
        if self.last is not None and now - self.last >= self.timeout:
            self.previous = None
            self.count = 0
        seen = []
        for points, labels in zip(result.hand_landmarks, result.handedness):
            if not labels or not labels[0].score >= 0.7:
                continue
            side = labels[0].category_name.lower()
            if side not in ("left", "right"):
                continue
            if not self.mirrored:
                side = "left" if side == "right" else "right"
            lm = np.array([[p.x, p.y, p.z] for p in points], dtype=np.float32)
            if lm.shape == (21, 3) and np.isfinite(lm).all():
                seen.append((side, lm))
        ids = self.ids.update([lm for _, lm in seen], now)
        if self.main not in self.ids.tracks:  # dopóki widać dawną dłoń, druga nie przejmuje sterowania
            self.main = None
        candidates = [(s, lm, k) for (s, lm), k in zip(seen, ids) if self.side is None or s == self.side]
        if len(candidates) != 1:
            self.message = "NIEJEDNOZNACZNA DLON" if candidates else "BRAK WYBRANEJ DLONI"
            self.count = 0
            return None
        side, lm, number = candidates[0]
        # Przy nałożonych dłoniach położenie nie rozstrzyga, więc zostaje strona podana przez model.
        if self.main is not None and number != self.main and not self.ids.unsure and self.main in ids:
            self.message = "ZAMIANA DLONI"
            self.count = 0
            return None
        if side != self.candidate:
            self.count = 0
            self.previous = None
            self.candidate = side
        if self.previous is not None:
            distance = np.linalg.norm(lm[:, :2] - self.previous[:, :2], axis=1)
            if np.median(distance) > 0.16 or distance[0] > 0.18:
                self.message = "ODRZUCONO SKOK"
                self.count = 0
                return None
        self.previous = lm
        self.main = number
        self.last = now
        self.count += 1
        if self.count < 4:
            self.message = f"STABILIZACJA {self.count}/4"
            return None
        self.side = side
        self.message = "PRAWA" if side == "right" else "LEWA"
        return lm


class WristControl:
    def __init__(self, cfg, profile=None, sensitivity=1.0):
        self.cfg = cfg
        self.target = zone(cfg)
        self.source = self.target if profile is None else profile
        self.sensitivity = sensitivity
        self.precise = False
        self.anchor = self.source.mean(axis=0)
        self.origin = self.target.mean(axis=0)
        self.last = None

    def toggle(self):
        if self.last is not None:
            self.anchor, self.origin = self.last
        self.precise = not self.precise

    def set_profile(self, profile):
        """Nowy zakres operatora z pełną czułością. None przywraca zakres z konfiguracji."""
        self.__init__(self.cfg, profile, self.sensitivity)

    def transform(self, lm):
        gain = self.sensitivity * (0.3 if self.precise else 1)
        ratio = np.ptp(self.target, axis=0) / np.ptp(self.source, axis=0)
        wrist = lm[0, :2].copy()
        pos = self.origin + (wrist - self.anchor) * gain * ratio
        clipped = np.clip(pos, *self.target)
        self.last = wrist, clipped
        adjusted = lm.copy()
        adjusted[:, :2] += clipped - wrist
        return adjusted, bool(np.any(pos != clipped))

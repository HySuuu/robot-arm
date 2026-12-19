"""Wybór dłoni i mapowanie nadgarstka do obszaru roboczego kamery."""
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


def load_profile(path: Path):
    try:
        return validate(json.loads(path.read_text(encoding="utf-8")))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Niepoprawny profil {path}") from exc


def save_profile(path, corners):
    bounds = validate(corners)
    with path.open("x", encoding="utf-8") as file:
        json.dump(bounds.tolist(), file)


class HandTracker:
    """Blokada strony dłoni i ciągłości pozycji. Nie rozpoznaje tożsamości osoby."""

    def __init__(self, hand, mirrored, timeout):
        self.side = None if hand == "auto" else hand
        self.mirrored = mirrored
        self.timeout = timeout
        self.previous = None
        self.last = None
        self.count = 0
        self.message = ""
        self.candidate = None

    def select(self, result, now):
        if self.last is not None and now - self.last >= self.timeout:
            self.previous = None
            self.count = 0
        candidates = []
        for points, labels in zip(result.hand_landmarks, result.handedness):
            if not labels or not labels[0].score >= 0.7:
                continue
            side = labels[0].category_name.lower()
            if side not in ("left", "right"):
                continue
            if not self.mirrored:
                side = "left" if side == "right" else "right"
            if self.side and side != self.side:
                continue
            lm = np.array([[p.x, p.y, p.z] for p in points], dtype=np.float32)
            if lm.shape == (21, 3) and np.isfinite(lm).all():
                candidates.append((side, lm))
        if len(candidates) != 1:
            self.message = "NIEJEDNOZNACZNA DLON" if candidates else "BRAK WYBRANEJ DLONI"
            self.count = 0
            return None
        side, lm = candidates[0]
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

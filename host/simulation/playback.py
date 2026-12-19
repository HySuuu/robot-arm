"""Sekwencja klatek dla symulatora Studio."""

import numpy as np

from host.motion.processing import LandmarkProcessor
from host.runtime.recording import read_recording


def sequence(path, cfg, ik):
    frames, times, gaps = read_recording(path)
    processor = LandmarkProcessor(cfg, use_ik=ik)
    if times is None:
        times = np.arange(len(frames)) / cfg.camera.fps
    for i in range(len(frames)):
        delay = times[i + 1] - times[i] if i + 1 < len(times) else 1 / cfg.camera.fps
        yield processor.process_recorded(frames, times, gaps, i).angles, delay, i + 1, len(frames)

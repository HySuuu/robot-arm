from pathlib import Path

import numpy as np
import pytest

from host.config import load_config
from host.runtime.recording import RecordingBuffer, read_recording, save_recorded_landmarks
from host.runtime.replay import run_replay
from host.simulation.playback import sequence

SAMPLE = Path(__file__).parent / "data/przyklad_dlon.npy"


def test_recording_chunks_preserve_points_and_gaps(tmp_path):
    path = tmp_path / "session.npz"
    buffer = RecordingBuffer(path, 10.0)
    buffer.MAX_FRAMES = 2
    points = np.zeros((21, 3))
    buffer.append(points, 10.25, False)
    points.fill(1)
    buffer.append(points, 10.5, True)
    buffer.append(points, 11.0, True)
    second = buffer.save()
    assert second and second != path
    frames, times, gaps = read_recording(path)
    np.testing.assert_array_equal(frames[:, 0, 0], [0, 1])
    np.testing.assert_array_equal(times, [0.25, 0.5])
    np.testing.assert_array_equal(gaps, [False, True])
    _, times, gaps = read_recording(second)
    np.testing.assert_array_equal(times, [0])
    np.testing.assert_array_equal(gaps, [True])


@pytest.mark.parametrize("ik", [False, True])
def test_studio_and_cli_replay_agree_after_tracking_loss(tmp_path, ik):
    cfg = load_config()
    path = tmp_path / "timed.npz"
    frames = list(np.load(SAMPLE)[::30])
    save_recorded_landmarks(
        frames, path, times=[0, 0.05, 0.1, 3, 3.1, 3.2], gaps=[False, True, False, True, False, False]
    )
    replay = run_replay(path, cfg, use_ik=ik, no_gui=True)
    studio = list(sequence(path, cfg, ik))
    assert len(studio) == len(replay) == 6
    np.testing.assert_allclose([row[0] for row in studio], [r.angles for r in replay])
    assert studio[2][1] == pytest.approx(2.9)

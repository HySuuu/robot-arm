"""Pełna sesja wizji bez okna: atrapa kamery i atrapa planera."""

import json
import subprocess
import sys
from threading import Event, current_thread
from time import monotonic

import cv2
import numpy as np
import pytest

from host.config import load_config

from .codes import Code
from .decision import SceneChanged, propose
from .faults import Fault, Message, message
from .jobs import Job, JobQueue
from .messages import BUILD, TEXT, text
from .profiles import LensProfiles
from .results import tower as plan_result
from .scattered import demo_scattered
from .session import State, VisionSession
from .vision import Profile, demo


class FakeSource:
    """Kamera, która podaje tylko klatki przekazane przez test."""

    def __init__(self, index, cfg):
        self.index = index
        self.latest = None
        self.error = ""
        self.mode = None
        self.frozen = False
        self.session = 0
        self.running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False
        return True

    def give(self, image):
        self.latest = (monotonic(), image)


@pytest.fixture
def session():
    plans = []

    def tower(cfg, tracks, cancel, progress, **options):
        plans.append([key for key, _ in tracks])
        progress(tracks[0][0], 1)
        s.during()
        n = len(tracks)
        return plan_result([], dict(count=n, completed=n, alignment=None, initial=[], options=options))

    s = VisionSession(load_config(), open_source=FakeSource, tower_planner=tower)
    s.plans, s.events, s.during = plans, [], lambda: None
    s.notify = s.events.append
    yield s
    s.close()


def pump(s, done):
    end = monotonic() + 5
    while not done():
        assert monotonic() < end, "Przekroczono czas testu"
        s.pump(0.05)


def filmed(s, image=None):
    s.set_mode(True)
    s.start_camera()
    image = demo_scattered() if image is None else image
    s.camera.give(image)
    s.tick()
    return image


def test_session_does_not_load_qt():
    code = "import sys, studio3.session; print([m for m in sys.modules if m.startswith('PySide')])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_full_session(session):
    s = session
    assert s.state is State.EMPTY and not s.allowed.scene
    s.set_mode(True)
    s.start_camera()
    camera = s.camera
    assert s.state is State.OPENING and camera.running
    image = demo_scattered()
    camera.give(image)
    s.tick()
    assert s.state is State.OBSERVING and len(s.tracks) == 9 and s.allowed.shape
    s.during = lambda: camera.give(image.copy())
    s.finish("tower")
    assert s.state is State.PLANNING and not s.allowed.idle and s.paused
    pump(s, lambda: s.worker is None)
    assert s.state is State.READY and s.events[-1] == "ready"
    assert s.plans == [[k for k, _ in s.reference]] and s.tower_result.report["replans"] == 0
    assert s.camera is None and not camera.running


def test_planner_needs_new_frame(session):
    filmed(session)
    session.finish("tower")
    pump(session, lambda: session.worker is None)
    assert session.info.code is Code.PLAN_NO_FRAME and session.tower_result is None
    assert session.state is State.OBSERVING


def test_removed_block_is_planned_again(session):
    s = session
    image = filmed(s)
    image[655:825, 620:700] = 27
    s.during = lambda: s.camera and s.camera.give(image.copy())
    s.finish("tower")
    pump(s, lambda: s.worker is None)
    assert [len(p) for p in s.plans] == [9, 8] and s.state is State.READY
    assert s.tower_result.report["replans"] == 1


def test_camera_lost_while_planning(session):
    s = session
    filmed(s)
    s.during = lambda: setattr(s.camera, "error", message(Code.CAMERA_NO_PICTURE))
    s.finish("tower")
    pump(s, lambda: s.worker is None)
    assert s.info.code is Code.PLAN_NO_FRAME and s.camera is None and s.tower_result is None
    assert s.state is State.EMPTY


def test_only_one_job(session):
    gate = Event()
    filmed(session)
    session.during = gate.wait
    session.finish("tower")
    with pytest.raises(Fault) as fault:
        session.finish("tower")
    assert fault.value.code is Code.BUSY
    gate.set()


def test_old_picture_blocks_everything(session):
    filmed(session)
    session.stamp -= 2
    session.camera.latest = (session.stamp, session.raw)
    session.tick()
    assert session.state is State.PAUSED and not session.allowed.scene
    with pytest.raises(Fault) as fault:
        session.finish(None)
    assert fault.value.code is Code.PICTURE_OLD


def test_measurement_and_resume_without_window(session):
    from .test_measurement import photo

    s = session
    image = filmed(s, photo((1, 4, -3)))
    s.measure_base()
    assert s.measurement.offset == pytest.approx((4, -3), abs=0.6) and s.allowed.report
    s.forget(Code.REASON_POSITION)
    assert not s.anchor and text(s.monitor) == "Pomiar podstawy nieważny • zmiana pozycji kamery"
    proposal = s.propose_resume("auto")
    assert proposal.visible == [2] and proposal.manual == []
    # Między pytaniem a odpowiedzią klocek zniknął z obrazu.
    image[655:825, 620:700] = 27
    s.camera.give(image.copy())
    with pytest.raises(SceneChanged) as fault:
        s.confirm_resume(proposal)
    assert fault.value.code is Code.SCENE_CHANGED and s.scene_change["changes"] and not s.plans


def demo_block():
    from host.simulation.workbench import Obstacle

    return Obstacle("Klocek Jenga", 245, 30, 0, 75, 25, 15, 0)


def test_proposal_marks_manual_reference():
    from .test_alignment import point

    tracks = [point(4, 4, -3), (99, demo_block())]
    p = propose(tracks, "1 2 3 5 @ 4 -3", (142.5, 0, 900))
    assert p.manual == [1, 2, 3] and p.visible == [5] and p.measurement is None
    assert p.model["reference_source"] == "wpis ręczny, bez pomiaru"


def test_lens_calibration_through_queue(session):
    frame, corners = demo()
    seen = []

    class Profiles:
        def calibrate(self, paths, cancel):
            seen.append((paths, cancel(), current_thread().name))
            return Profile(frame.shape[1::-1], []), 0.25

    s = session
    s.profiles = Profiles()
    s.example()
    s.calibrate(["a.png"])
    assert s.state is State.CALIBRATING
    pump(s, lambda: s.worker is None)
    assert seen == [(["a.png"], False, "obliczenia")]
    assert s.state is State.CORNERS and s.info.code is Code.LENS_DONE and "0.250" in text(s.info)


def test_profiles_round_trip(tmp_path):
    frame, corners = demo()
    path = tmp_path / "kamera.json"
    path.write_text("stary", encoding="utf-8")
    service = LensProfiles()
    with pytest.raises(Fault) as fault:
        service.load(path, frame)
    assert fault.value.code is Code.PROFILE_INVALID
    good = Profile(frame.shape[1::-1], np.asarray(corners).tolist())
    service.save(path, good, frame)
    assert np.allclose(service.load(path, frame).corners, corners)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        service.save(path, Profile((10, 10), good.corners), frame)
    assert path.read_bytes() == before and [p.name for p in tmp_path.iterdir()] == ["kamera.json"]
    path.write_text(json.dumps(dict(inne=1)), encoding="utf-8")
    with pytest.raises(Fault):
        service.load(path, frame)


def test_queue_order_progress_and_errors():
    q = JobQueue()

    def broken(cancel, progress):
        progress(3, 4)
        raise Fault(Code.FIELDS_NONE)

    first, second = q.submit(Job(broken)), q.submit(Job(lambda *_: 7))
    events = []
    while len(events) < 3:
        events += q.poll(2)
    assert [(kind, job, data) for kind, job, data in events] == [
        ("progress", first, (3, 4)),
        ("done", first, ()),
        ("done", second, ()),
    ]
    assert first.error.code is Code.FIELDS_NONE and second.result == 7 and second.error is None
    q.close()
    assert q.submit(Job(lambda *_: 8)) and q.poll(2)[0][1].result == 8  # po zamknięciu działa ponownie
    q.close()


def test_queue_time_limit_and_cancel():
    def endless(cancel, progress):
        while not cancel():
            pass
        raise InterruptedError

    job = Job(endless, limit_s=0.03)
    job.run()
    assert job.error.code is Code.PLAN_TIME
    q = JobQueue()
    running, waiting = q.submit(Job(endless)), q.submit(Job(lambda *_: 1))
    q.close()
    assert running.error.code is waiting.error.code is Code.PLAN_CANCELLED and waiting.result is None


def test_abandoned_job_is_ignored(session):
    filmed(session)
    session.jobs.submit(Job(lambda *_: "stary wynik"))
    session.pump(1)
    assert session.tower_result is None and session.state is State.OBSERVING


def test_every_code_has_text():
    assert set(TEXT) | set(BUILD) == set(Code) and not set(TEXT) & set(BUILD)
    assert text(None) == "" and text(Code.PLAN_CANCELLED) == "Anulowano"
    assert text(message(ValueError("x"))) == "x" and str(Fault(Code.FIELDS_NEAR, key=5)).startswith("ID 5 ")
    assert text(Message(Code.MEASURE_VOID)) == "Pomiar podstawy nieważny"


def test_logic_has_no_user_texts():
    """Sesja, kolejka i decyzje przekazują kody, a nie gotowe zdania."""
    import ast
    from pathlib import Path

    for name in ("session", "jobs", "decision", "source", "profiles", "resume"):
        tree = ast.parse(Path(__file__).with_name(f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                assert getattr(node.exc.func, "id", "") not in ("ValueError", "OSError"), (name, node.lineno)


def test_open_photo_without_markers(session, tmp_path):
    path = tmp_path / "a.png"
    cv2.imwrite(str(path), demo()[0])
    session.open_photo(path)
    assert session.state is State.CORNERS and session.info.data == dict(number=1)
    for xy in ((0, 0), (480, 0), (480, 600), (0, 600)):
        session.corner(*xy)
    session.finish(None)
    assert session.state is State.READY and len(session.selected) == 3

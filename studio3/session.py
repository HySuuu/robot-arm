"""Sesja wizji: stan, obserwacja, kalibracja i planowanie. Nie zależy od okna ani Qt.

Okno rejestruje notify(zdarzenie) i pokazuje stan sesji. Wszystkie metody wywołuje
jeden wątek. Obliczenia działają w JobQueue, a ich wyniki odbiera pump().
"""

from dataclasses import dataclass, replace
from enum import Enum
from math import hypot
from time import monotonic, perf_counter_ns
import uuid

import cv2

from host.simulation.tower import slot
from host.stand import TOWER
from host.vision.device import identify as camera_identity

from .codes import Code
from .decision import SceneChanged, check_fields, check_scene, propose, reference, still_valid
from .evidence import Evidence, plane
from .faults import Fault, Message, message
from .jenga import capacity
from .jobs import Job, JobQueue
from .latency import Latency
from .measurement import Origin, Source, block_of, context, differences, load, now, photo_origin, save, take
from .profiles import LensProfiles
from .results import PlanKind, sorting, tower
from .scattered import demo_scattered, overlay, plan_scattered
from .scene_diff import compare
from .source import OpenCVSource
from .vision import Profile, Tracker, annotated, automatic, demo, image_file, inspect, mark_doubts
from .watch import Observer, board_demo, changed, distance, locate, retry

PLAN_S = 180  # limit czasu jednego planowania
FRESH_S = 1  # starsza klatka nie potwierdza sceny
REPLANS = 2
TOWER_MM = 60  # obrys wieży z przesunięciem perspektywy górnej warstwy


class State(Enum):
    EMPTY = "brak obrazu"
    OPENING = "otwieranie kamery"
    CORNERS = "zaznaczanie narożników"
    OBSERVING = "obserwacja"
    PAUSED = "brak wiarygodnej obserwacji"
    CALIBRATING = "kalibracja obiektywu"
    PLANNING = "planowanie"
    READY = "wynik gotowy"


@dataclass(frozen=True)
class Allowed:
    """Co wolno zrobić w bieżącym stanie."""

    idle: bool
    device: bool
    watch: bool
    recover: bool
    resume: bool
    replay: bool
    report: bool
    scene: bool
    sort: bool
    shape: bool


def plan_tower(cfg, tracks, cancel, progress, **options):
    return tower(*plan_scattered(cfg, tracks, cancel, progress, **options))


def plan_sort(cfg, items, mode, cancel):
    return sorting(*retry(items, cfg, mode, cancel, automatic))


class VisionSession:
    def __init__(
        self,
        cfg,
        *,
        open_source=OpenCVSource,
        jobs=None,
        profiles=None,
        tower_planner=plan_tower,
        sort_planner=plan_sort,
        identify_device=camera_identity,
    ):
        self.cfg = cfg
        self.open_source = open_source
        self.jobs = jobs or JobQueue()
        self.profiles = profiles or LensProfiles()
        self.tower_planner = tower_planner
        self.sort_planner = sort_planner
        self.identify_device = identify_device
        self.notify = lambda event: None
        self.failure = None  # wyjątek ostatniego planu, np. z trasą do kolizji

        self.info = None
        self.monitor = None
        self.picture = None
        self.notice = None

        self.jenga = False
        self.device = cfg.camera.index
        self.camera = None
        self.camera_session = 0
        self.stamp = 0
        self.latency = Latency()
        self.painted = None  # wywołaj z perf_counter_ns po narysowaniu klatki
        self.paused = False  # kalibracja i planowanie wstrzymują pobieranie klatek

        self.raw = None
        self.origin = None
        self.profile = None
        self.setting = False
        self.auto_map = False
        self.mat = None
        self.tracks = []
        self.doubts = []  # niepewne obrysy, blokują planowanie
        self.tracker = Tracker()
        self.camera_xyz = None
        self.height_for = None  # urządzenie, dla którego zmierzono pozycję kamery
        self.observer = Observer()
        self.evidence = None

        self.measurement = None  # ostatni pomiar podstawy, także odrzucony
        self.measured_frame = None

        self.worker = None
        self.lens_job = False
        self.plan_mode = None
        self.replans = 0
        self.defer = None
        self.resume_fields = None
        self.base_used = None  # pomiar wpisany po @ przy wznowieniu
        self.reference = []
        self.reference_mat = None
        self.reference_stamp = None
        self.renumbered = None
        self.scene_change = None  # ostatnia różnica, która odrzuciła plan
        self.selected = []
        self.result_plan = None  # PlanResult przyjętego planu
        self.ready = False

    # Stan

    @property
    def state(self):
        if self.ready:
            return State.READY
        if self.worker is not None:
            return State.CALIBRATING if self.lens_job else State.PLANNING
        if self.raw is None:
            return State.OPENING if self.camera else State.EMPTY
        if self.setting:
            return State.CORNERS
        return State.OBSERVING if self.tracks else State.PAUSED

    @property
    def allowed(self):
        idle = self.worker is None
        seen = idle and bool(self.tracks) and not self.setting
        source = bool(self.evidence and self.evidence.state == "źródło")
        ok = seen and (source or not self.evidence)
        n = len(self.tracks)
        sure = ok and not self.doubts
        return Allowed(
            idle=idle,
            device=idle and self.camera is None,
            watch=seen and self.camera is not None,
            recover=bool(seen and not self.doubts and self.auto_map and self.camera and source),
            resume=bool(ok and not self.unclear(True) and self.jenga and self.auto_map and not self.evidence),
            replay=idle and self.jenga,
            report=idle and self.current,
            scene=sure,
            sort=sure and (not self.jenga or n <= 3),
            shape=sure and (not self.jenga or (self.auto_map and n <= capacity(self.cfg))),
        )

    def unclear(self, tower=False):
        """Niepewne obrysy. Przy wznowieniu pola wieży potwierdza użytkownik, więc wieża ich nie liczy."""
        return [d for d in self.doubts if not (tower and hypot(d.x - TOWER[0], d.y - TOWER[1]) <= TOWER_MM)]

    def require_clear(self, tower=False):
        found = self.unclear(tower)
        if found:
            raise Fault(Code.DOUBT, x=found[0].x, y=found[0].y, reason=found[0].reason, count=len(found))

    @property
    def fresh(self):
        return (
            self.camera is not None
            and not self.camera.frozen
            and monotonic() - self.stamp < FRESH_S
        )

    @property
    def current(self):
        m = self.measurement
        return m is not None and m.context == context(self.origin, self.profile, self.camera_xyz)

    def plan_of(self, kind):
        return self.result_plan if self.result_plan and self.result_plan.kind is kind else None

    @property
    def tower_result(self):
        return self.plan_of(PlanKind.TOWER)

    @property
    def batch(self):
        plan = self.plan_of(PlanKind.SORT)
        return plan and plan.data

    @property
    def reordered(self):
        return bool(self.result_plan and self.result_plan.reordered)

    @property
    def anchor(self):
        """Zapis przesunięcia po znaku @, tylko z aktualnego i przyjętego pomiaru."""
        return self.measurement.anchor if self.current else ""

    def say(self, value, **data):
        self.info = Message(value, data) if data else message(value)
        self.notify("info")

    def tell(self, value=None, **data):
        self.monitor = None if value is None else Message(value, data) if data else message(value)
        self.notify("monitor")

    def show(self, image):
        self.picture = image
        self.notify("picture")

    def changed(self):
        self.notify("state")

    # Źródło obrazu

    def use_source(self, origin):
        """Nowe źródło obrazu. Pozycja kamery obowiązuje tylko dla tego samego urządzenia."""
        self.forget(Code.REASON_SOURCE)
        self.origin = origin
        self.ready = False
        if self.camera_xyz and self.height_for not in (None, origin.device):
            self.camera_xyz = None
            self.notice = Code.SOURCE_CHANGED
        self.height_for = origin.device if self.camera_xyz else None

    def change_device(self, index):
        self.device = index
        self.forget(Code.REASON_DEVICE)

    def start_camera(self):
        self.stop()
        self.raw = self.profile = None
        self.use_source(Origin(Source.CAMERA, f"kamera {self.device}", uuid.uuid4().hex))
        self.invalidate()
        self.setting = False
        self.picture = None
        self.notify("opening")
        self.stamp = 0
        self.evidence = None
        self.latency = Latency()
        self.camera_session = 0
        self.paused = False
        self.camera = self.open_source(self.device, self.cfg)
        self.camera.start()
        self.changed()

    def stop(self):
        if self.camera:
            camera, self.camera = self.camera, None
            camera.stop()
        self.painted = None
        self.evidence = None
        self.tell()
        self.forget(Code.REASON_STOPPED)
        self.changed()

    def close(self):
        self.stop()
        self.jobs.close()
        self.worker = None

    def open_photo(self, path):
        image, origin = image_file(path), photo_origin(path)
        self.stop()
        self.use_source(origin)
        self.raw = image
        self.map_or_corners()

    def example(self):
        self.stop()
        self.auto_map = False
        self.use_source(Origin(Source.DEMO, "obraz wbudowany", "demo"))
        self.raw, corners = demo(self.jenga)
        self.profile = Profile(self.raw.shape[1::-1], corners)
        self.setting = False
        self.refresh()

    def platform_demo(self):
        self.stop()
        self.camera_xyz = None
        self.use_source(Origin(Source.DEMO, "obraz wbudowany", "demo"))
        self.raw = demo_scattered() if self.jenga else board_demo()
        self.profile = None
        self.map_colors()

    def tick(self):
        """Cykliczne odświeżenie z zegara okna albo pętli programu."""
        if not self.paused:
            self.poll()

    def poll(self):
        if self.camera is None:
            return
        if self.camera.error:
            error = self.camera.error
            self.stop()
            self.raw = self.origin = None
            # Pod tym numerem może wrócić inne urządzenie.
            self.camera_xyz = self.height_for = None
            self.setting = False
            self.invalidate()
            self.say(error)
            return
        latest = self.camera.latest
        if latest is None or latest[0] == self.stamp:
            if self.stamp and not self.fresh:
                self.invalidate()
                self.observer.hits = self.observer.scatter = 0
                self.tell(Code.CAMERA_FROZEN if self.camera.frozen else Code.CAMERA_WAITING)
            return
        start_ns = perf_counter_ns()
        self.stamp, frame, *read_ns = latest
        if self.camera.session != self.camera_session:
            # Po przerwie pod tym numerem może być inne urządzenie albo inny kadr.
            self.camera_session = self.camera.session
            self.use_source(replace(self.origin, session=uuid.uuid4().hex))
            self.camera_xyz = self.height_for = None
            self.notice = Code.CAMERA_BACK
            self.raw = None
        if self.raw is None or frame.shape != self.raw.shape:
            self.raw = frame
            self.forget(Code.REASON_SIZE)
            self.map_or_corners()
        else:
            self.raw = frame
            self.analyze()
        if read_ns and self.camera:
            ready_ns, latency = perf_counter_ns(), self.latency
            self.painted = lambda shown: latency.add(read_ns[0], start_ns, ready_ns, shown)
            self.notify("frame")

    # Mapowanie i obserwacja

    def set_mode(self, jenga):
        self.jenga = jenga
        self.refresh()

    def refresh(self):
        """Nowe śledzenie i analiza bieżącej klatki."""
        self.ready = False
        self.evidence = None
        self.observer = Observer()
        self.tell()
        self.forget(Code.REASON_MAPPING)
        if self.notice:
            self.tell(self.notice)
            self.notice = None
        self.tracker = Tracker()
        if self.raw is not None:
            self.analyze()
        self.changed()

    def map_or_corners(self):
        """Mapuje platformę po kolorach, a bez znaczników prosi o narożniki maty."""
        self.profile = None
        try:
            locate(self.raw)
        except (ValueError, cv2.error):
            self.reset()
        else:
            self.map_colors()

    def map_colors(self):
        if self.raw is None:
            raise Fault(Code.PICTURE_MISSING)
        if self.profile is None:
            self.profile = Profile(self.raw.shape[1::-1], [])
        self.auto_map = True
        self.setting = False
        self.refresh()

    def reset(self):
        self.evidence = None
        self.auto_map = False
        self.observer = Observer()
        self.tell()
        self.forget(Code.REASON_MAT)
        if self.raw is None:
            raise Fault(Code.PICTURE_MISSING)
        if not self.profile:
            self.profile = Profile(self.raw.shape[1::-1], [])
        self.profile.corners = []
        self.setting = True
        self.tracker = Tracker()
        self.analyze()

    def corner(self, x, y):
        self.profile.corners.append([x, y])
        self.setting = len(self.profile.corners) < 4
        self.analyze()

    def set_camera_position(self, xyz):
        """Środek optyczny w układzie robota. Z równe 0 wyłącza korektę."""
        if 0 < xyz[2] <= 3 * self.cfg.block.height_mm:
            raise Fault(Code.CAMERA_LOW)
        self.forget(Code.REASON_POSITION)
        self.camera_xyz = tuple(xyz) if xyz[2] else None
        self.height_for = self.origin.device if self.origin and self.camera_xyz else None
        self.refresh()

    def invalidate(self):
        if self.evidence:
            self.evidence.reset()
        self.tracks, self.doubts = [], []
        self.notify("tracks")
        self.changed()

    def analyze(self):
        try:
            corrected = self.profile.correct(self.raw)
            if self.auto_map:
                self.profile.corners = []
                self.profile.corners = locate(corrected)
            if self.setting:
                self.invalidate()
                image = corrected.copy()
                for x, y in self.profile.corners:
                    cv2.circle(image, (round(x), round(y)), 6, (40, 220, 210), -1)
                self.show(image)
                self.say(Code.CORNER, number=len(self.profile.corners) + 1)
                return
            corners = self.profile.corners
            if self.jenga and self.auto_map:
                corners = plane(corners, self.camera_xyz, self.cfg.block.height_mm)
            items, self.doubts, self.mat = inspect(corrected, corners, self.jenga, wide=self.auto_map, size=self.cfg.block)
            if self.camera and self.evidence and self.evidence.update_blocked(self.mat, self.stamp):
                self.tracks = []
                self.notify("tracks")
                self.show(self.mat)
                self.tell(Code.OBSERVING_HIDDEN)
                self.changed()
                return
            self.tracks = self.tracker.update(items)
            self.follow()
            preview = mark_doubts(annotated(self.mat, self.tracks), self.doubts)
            if self.jenga and self.auto_map:
                overlay(preview, self.cfg.block)
            self.show(preview)
            self.notify("tracks")
            self.say(
                Code.OBSERVED,
                count=len(items),
                platform=self.auto_map,
                lens=self.profile.matrix is not None,
                mode=self.camera and self.camera.mode,
                doubts=self.doubts,
            )
            self.changed()
        except (cv2.error, ValueError, TypeError) as exc:
            self.invalidate()
            self.observer.hits = self.observer.scatter = 0
            self.tell(Code.OBSERVING_PAUSED)
            self.show(self.raw)
            self.say(exc)

    def follow(self):
        """Potwierdza przeniesienie klocka na podstawie kolejnych klatek."""
        if self.camera and self.evidence:
            state = self.evidence.update(self.tracks, self.mat, self.stamp, checked=True)
            self.tell(
                {
                    "cel": Code.EVIDENCE_GOAL,
                    "źródło": Code.EVIDENCE_SOURCE,
                    "obrót": Code.EVIDENCE_YAW,
                }.get(state, Code.EVIDENCE_NONE)
            )
        elif self.camera and self.observer.reference:
            self.tell(self.observer.update(self.tracks, self.jenga))

    def watch_field(self, tracks, mat, key, field):
        """Obserwacja klocka przenoszonego na pole wieży. Lista i mata z chwili wyboru."""
        if not self.fresh or not self.tracks or not compare(tracks, self.tracks, mat, self.mat).same:
            raise Fault(Code.SCENE_CHANGED_CHOICE)
        goal = slot(field - 1, self.cfg.block)
        self.evidence = Evidence(tracks, key, (goal.x, goal.y), goal.yaw, goal.z + goal.height, self.camera_xyz, mat)
        self.tell(Code.EVIDENCE_WAIT, key=key, field=field)
        self.changed()

    def watch_goal(self, tracks, key, goal):
        self.observer.remember(tracks, key, goal)
        self.tell(Code.WATCHING, key=key, x=goal[0], y=goal[1])

    def recovery(self):
        self.poll()
        e = self.evidence
        if not (self.fresh and e and e.state == "źródło" and self.auto_map):
            raise Fault(Code.SOURCE_UNCONFIRMED)
        keys = [key for key, obj in self.tracks if distance(e.source, obj) <= 5]
        if len(keys) != 1:
            raise Fault(Code.SOURCE_AMBIGUOUS)
        self.finish("tower", defer=keys[0])

    # Profil obiektywu

    def save_profile(self, path):
        if self.setting or self.raw is None or self.profile is None:
            raise Fault(Code.CORNERS_MISSING)
        self.profiles.save(path, self.profile, self.raw)

    def load_profile(self, path):
        if self.raw is None:
            raise Fault(Code.PICTURE_MISSING)
        profile = self.profiles.load(path, self.raw)
        unknown = False
        if self.camera and profile.camera_id:
            found = self.identify_device(self.device)
            if found.id and found.id != profile.camera_id:
                raise Fault(Code.LENS_CAMERA, name=profile.camera_name or profile.camera_id)
            unknown = not found.id
        self.profile = profile
        self.auto_map = False
        self.setting = False
        self.refresh()
        if unknown:
            self.tell(Code.LENS_CAMERA_UNKNOWN, name=profile.camera_name or profile.camera_id)

    def calibrate(self, paths):
        if self.raw is None:
            raise Fault(Code.PICTURE_MISSING)
        paths = list(paths)
        self.work(lambda cancel, _: self.profiles.calibrate(paths, cancel), True)

    # Pomiar podstawy

    def forget(self, reason=None):
        """Unieważnia pomiar podstawy po zmianie kamery, obrazu lub kalibracji."""
        if self.measurement is None:
            return
        self.measurement = self.measured_frame = None
        self.notify("measurement")
        self.tell(Code.MEASURE_VOID, reason=reason)
        self.changed()

    def measure_base(self):
        self.forget()
        if self.camera:
            self.poll()
            if not self.fresh:
                raise Fault(Code.PICTURE_OLD)
        if not self.auto_map or self.origin is None:
            raise Fault(Code.MAP_MISSING)
        if self.origin.source is Source.CAMERA and self.origin.device != f"kamera {self.device}":
            raise Fault(Code.CAMERA_OTHER, device=self.origin.device)
        age = monotonic() - self.stamp if self.camera else None
        self.accept_measurement(take(self.tracks, self.origin, self.profile, self.camera_xyz, age, self.cfg.block))

    def accept_measurement(self, m):
        self.measurement = m
        self.measured_frame = self.raw.copy()
        if m.error:
            self.say(m.error)
        else:
            self.say(Code.MEASURED, count=len(m.blocks), anchor=m.anchor[2:], source=m.origin.source.value)
        self.tell()
        self.notify("measurement")
        self.changed()

    def save_measurement(self, path):
        if not self.current:
            raise Fault(Code.MEASURE_NONE)
        save(path, self.measured_frame, self.measurement)

    def replay(self, path):
        """Odtwarza zapisany pomiar i porównuje wynik z raportem."""
        report, image, origin = load(path)
        if block_of(report).size != self.cfg.block.size:
            raise Fault(Code.MEASURE_BLOCK)
        self.stop()
        self.use_source(origin)
        self.raw = image
        self.camera_xyz = tuple(report["camera_xyz_mm"]) if report["camera_xyz_mm"] else None
        self.height_for = origin.device if self.camera_xyz else None
        self.profile = Profile(tuple(image.shape[1::-1]), [], report.get("matrix"), report.get("distortion"))
        self.map_colors()
        if not self.tracks:
            return
        self.accept_measurement(take(self.tracks, origin, self.profile, self.camera_xyz, size=self.cfg.block))
        self.tell(Code.MEASURE_REPLAYED, time=report["time"], differences=differences(report, self.measurement))

    # Wznowienie i planowanie

    def propose_resume(self, fields):
        measurement = self.measurement if self.current else None
        return propose(self.tracks, fields, self.camera_xyz, self.mat, measurement, size=self.cfg.block, layers=capacity(self.cfg) // 3)

    def confirm_resume(self, proposal):
        """Użytkownik potwierdził pola. Scena i pomiar muszą być nadal aktualne."""
        if self.camera:
            self.poll()
        try:
            check_scene(proposal, self.tracks, self.mat)
        except SceneChanged as exc:
            self.reject_scene(exc.diff)
            raise
        if proposal.measurement is not None and not self.current:
            raise Fault(Code.MEASURE_EXPIRED)
        self.finish("tower", proposal=proposal)

    def finish(self, mode, *, defer=None, proposal=None):
        """Zatwierdza obserwację. Bez mode przekazuje obiekty, z mode liczy plan."""
        if self.worker is not None:
            raise Fault(Code.BUSY)
        if self.camera:
            self.poll()
            if not self.fresh:
                raise Fault(Code.PICTURE_OLD)
        if mode == "tower" and not (self.jenga and self.auto_map):
            raise Fault(Code.PLAN_TOWER_MAP)
        if self.evidence and self.evidence.state != "źródło":
            raise Fault(Code.EVIDENCE_NEEDED)
        if proposal is not None:
            check_fields(proposal, self.tracks, self.camera_xyz)
        self.resume_fields = proposal and proposal.fields
        self.base_used = proposal and proposal.measurement
        self.defer = defer
        self.replans = 0
        self.plan_mode = mode
        if not self.tracks:
            raise Fault(Code.PLAN_NO_OBJECTS)
        self.require_clear(proposal is not None)
        self.scene_change = None
        self.result_plan = None
        self.remember()
        if mode is None:
            self.accept()
        else:
            self.plan()

    def remember(self):
        """Plan powstaje tylko z tej obserwacji. Kopia nie zmieni się z kolejną klatką."""
        self.reference = list(self.tracks)
        self.selected = [obj for _, obj in self.tracks]
        self.reference_mat = None if self.mat is None else self.mat.copy()
        self.reference_stamp = self.stamp if self.camera else None

    def scene_differs(self):
        """Różnica względem obserwacji planu albo None, gdy plan nadal pasuje."""
        self.renumbered = None
        if not self.jenga:
            return "Zmiana sceny" if changed(self.reference, self.tracks) else None
        diff = compare(self.reference, self.tracks, self.reference_mat, self.mat)
        self.renumbered = diff.renumbered
        if diff.same:
            return None
        self.reject_scene(diff)
        return diff

    def reject_scene(self, diff):
        self.scene_change = dict(
            time=now(),
            device=self.origin.device if self.origin else None,
            plan_age_s=self.stamp - self.reference_stamp if self.camera and self.reference_stamp else None,
            **diff.report(),
        )

    def plan(self):
        cfg, mode, items, tracks = self.cfg, self.plan_mode, list(self.selected), list(self.reference)
        options = dict(defer=self.defer, resume=self.resume_fields, camera=self.camera_xyz)
        if mode == "tower":
            self.work(lambda cancel, progress: self.tower_planner(cfg, tracks, cancel, progress, **options), False)
        else:
            self.work(lambda cancel, _: self.sort_planner(cfg, items, mode, cancel), False)

    def work(self, fn, lens):
        if self.worker is not None:
            raise Fault(Code.BUSY)
        self.paused = lens or not self.evidence
        self.lens_job = lens
        self.ready = False
        self.worker = Job(
            fn,
            limit_s=None if lens else PLAN_S,
            frame=self.stamp if self.camera else None,
            session=self.camera_session if self.camera else None,
            evidence=self.evidence,
        )
        self.say(Code.LENS_RUNNING if lens else Code.PLAN_RUNNING)
        self.changed()
        self.jobs.submit(self.worker)

    def pump(self, timeout=0):
        """Odbiera zdarzenia z kolejki obliczeń. Wyniki porzuconych zadań pomija."""
        for kind, job, data in self.jobs.poll(timeout):
            if job is not self.worker:
                continue
            if kind == "progress":
                self.tell(Code.PLAN_PICKUP, key=data[0], field=data[1])
            else:
                self.complete()

    def complete(self):
        job, self.worker = self.worker, None
        self.paused = False
        self.changed()
        try:
            if self.lens_job:
                self.complete_lens(job)
            elif self.confirm_plan(job):
                self.accept_plan(job)
        except (Fault, ValueError) as exc:
            self.say(exc)
            self.changed()

    def complete_lens(self, job):
        self.poll()  # utrata kamery w czasie obliczeń
        if job.error:
            self.say(job.error)
            return
        if job.context["session"] is not None and (not self.camera or job.context["session"] != self.camera_session):
            raise Fault(Code.LENS_INTERRUPTED)
        if self.raw is None:
            raise Fault(Code.LENS_LOST)
        profile, rms = job.result
        if tuple(profile.size) != self.raw.shape[1::-1]:
            raise Fault(Code.LENS_OTHER_SIZE)
        self.profile = profile
        self.reset()
        self.say(Code.LENS_DONE, rms=rms)

    def confirm_plan(self, job):
        """True, gdy plan pasuje do nowej klatki. False, gdy ruszyło nowe planowanie."""
        frame, session = job.context["frame"], job.context["session"]
        if self.camera is None:
            if frame is not None:
                raise Fault(Code.PLAN_CAMERA_LOST)
            return True
        self.poll()
        if self.camera and session != self.camera_session:
            raise Fault(Code.PLAN_INTERRUPTED)
        if not self.fresh or not self.tracks or self.stamp == frame:
            raise Fault(Code.PLAN_NO_FRAME)
        if self.plan_mode == "tower" and not self.auto_map:
            raise Fault(Code.MAP_LOST)
        if job.context["evidence"] is not self.evidence or (self.evidence and self.evidence.state != "źródło"):
            raise Fault(Code.PLAN_EVIDENCE)
        if self.resume_fields is not None and job.error:
            return True
        diff = self.scene_differs()
        if self.resume_fields is not None:
            if diff:
                raise SceneChanged(diff)
            if not still_valid(job.result.report, self.tracks, self.resume_fields, self.camera_xyz, self.renumbered, self.cfg.block):
                raise Fault(Code.FIELDS_CHANGED)
        if self.jenga and diff and diff.blocked:
            raise Fault(Code.PLAN_HIDDEN, diff=diff)
        self.require_clear(self.resume_fields is not None)
        if not diff:
            return True
        if self.replans >= REPLANS:
            raise Fault(Code.PLAN_MOVING)
        self.replans += 1
        if self.defer is not None and self.renumbered is not None:
            self.defer = self.renumbered.get(self.defer)
        self.remember()
        self.plan()
        self.tell(Code.PLAN_AGAIN, diff=diff, number=self.replans)
        return False

    def accept_plan(self, job):
        if job.error:
            self.say(job.error)
            self.failure = job.failure
            self.notify("failure")
            return
        if self.plan_mode == "tower":
            report = job.result.report
            report["replans"] = self.replans
            report["camera_xyz_mm"] = self.camera_xyz
            if report["alignment"] and reference(report["alignment"], self.base_used):
                report["base_measurement"] = self.base_used.report()
        elif job.result.reordered:
            self.selected.reverse()
        self.result_plan = job.result
        self.accept()

    def accept(self):
        self.stop()
        self.ready = True
        self.notify("ready")

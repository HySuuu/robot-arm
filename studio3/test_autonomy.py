"""Samodzielne układanie w symulacji: fazy, potwierdzenia, awarie, limity i wznawianie."""

from dataclasses import replace
import json

import pytest

from host.config import load_config
from host.simulation.tower import slot
from tools import autonomy_trials

from .autonomy import (
    Attempts,
    Checkpoint,
    Failure,
    Force,
    Grip,
    Look,
    Phase,
    Rules,
    Stopped,
    Task,
    verify,
)
from .autonomy_sim import Fault, Inject, World, quick_plan, table, truth

CFG = load_config()
CAMERA = (200, 0, 900)
RULES = Rules.of(CFG)


def setup(*inject, blocks=5, path=None, planner=quick_plan, **options):
    world = World(CFG, table(blocks), CAMERA, inject=inject, **options)
    return world, Task(CFG, world, camera=CAMERA, path=path, planner=planner)


def run(*inject, **options):
    world, task = setup(*inject, **options)
    task.start()
    return world, task, task.run()


def failure(*inject, **options):
    world, _, report = run(*inject, **options)
    assert not truth(world, report)
    return report["failure"], report["completed"]


# Przebieg i obserwacje


def test_builds_whole_tower():
    world, task, report = run(blocks=9)
    assert report["completed"] == 9 and report["failure"] is None and not report["holding"]
    assert sorted((round(b.x), round(b.y), b.z) for b in world.tower) == sorted(
        (round(slot(i).x), round(slot(i).y), slot(i).z) for i in range(9)
    )
    assert task.phase is Phase.DONE and not world.halted
    json.dumps(report, allow_nan=False)


def test_every_phase_has_its_own_observation():
    _, _, report = run(blocks=3)
    rows = report["log"][:-1]
    cycle = ["OBSERVE", "APPROACH", "GRASP", "LIFT", "TRANSPORT", "RELEASE", "RETRACT", "VERIFY"]
    assert [r["phase"] for r in rows[1:]] == cycle * 3
    for row in rows:
        assert row["seen"] is not None and row["seen"] >= row["start"], row


def test_old_frames_do_not_count():
    world, task = setup()
    world.look = lambda: Look(-1.0, [])
    with pytest.raises(Stopped) as error:
        task.start()
    assert error.value.failure is Failure.NO_IMAGE


def test_one_frame_repeated_is_not_three():
    world, task = setup()
    first = world.look()
    world.look = lambda: first
    with pytest.raises(Stopped) as error:
        task.start()
    assert error.value.failure is Failure.NO_IMAGE


def test_only_simulated_world():
    world = World(CFG, table(1), CAMERA)
    world.simulated = False
    with pytest.raises(ValueError, match="tylko w symulacji"):
        Task(CFG, world, camera=CAMERA)


# Chwyt i transport


def test_grip_rules():
    def readings(*values):
        return [Force(i, v) for i, v in enumerate(values)]

    grip = Grip(RULES)
    with pytest.raises(Stopped, match="FSR"):
        grip.after(readings(600, 600, 600))  # bez odczytu przy otwartych szczękach
    grip.before(readings(10, 12, 9))
    with pytest.raises(Stopped) as error:
        grip.after(readings(600, 240, 600))
    assert error.value.failure is Failure.EMPTY
    grip.after(readings(250, 600, 600))
    grip.keep(Force(1, 0))
    grip.keep(Force(2, 0))
    grip.keep(Force(3, 200))  # między progami: zanik się kończy, chwytu to nie potwierdza
    grip.keep(Force(4, 0))
    grip.keep(Force(5, 0))
    with pytest.raises(Stopped) as error:
        grip.keep(Force(6, 0))
    assert error.value.failure is Failure.LOST


def test_transport_stops_when_block_falls():
    world, task, report = run(Inject(Fault.DROP_AWAY, Phase.TRANSPORT, 1, 9))
    row = next(r for r in report["log"] if r["phase"] == "TRANSPORT")
    assert row["result"] == "LOST"
    after = world.moves[world.moves.index("transport") + 1]
    assert after == "postój" and "otwarcie" not in world.moves  # nie wiadomo, czy szczęki są puste
    assert report["failure"] == "LOST" and report["holding"]


def test_dropped_block_is_found_and_placed():
    world, _, report = run(Inject(Fault.DROP, Phase.TRANSPORT, 2))
    assert report["completed"] == 5 and report["failed_attempts"] == 1
    assert not truth(world, report)


@pytest.mark.parametrize(
    "fault,phase,expected",
    [
        (Fault.FORCE_DEAD, Phase.APPROACH, "NO_FORCE"),
        (Fault.FORCE_DEAD, Phase.TRANSPORT, "NO_FORCE"),
        (Fault.FORCE_LOW, Phase.TRANSPORT, "LOST"),
        (Fault.FORCE_HIGH, Phase.APPROACH, "FORCE_STUCK"),
        (Fault.FORCE_HIGH, Phase.LIFT, "NOT_RELEASED"),
        (Fault.STICK, Phase.RELEASE, "NOT_RELEASED"),
        (Fault.FROZEN, Phase.LIFT, "NO_IMAGE"),
        (Fault.DARK, Phase.VERIFY, "HIDDEN"),
        (Fault.SHIFT, Phase.RELEASE, "MISPLACED"),
        (Fault.TURN, Phase.RELEASE, "MISPLACED"),
        (Fault.BUMP, Phase.RETRACT, "TOWER_MOVED"),
        (Fault.HAND, Phase.RETRACT, "HIDDEN"),
        (Fault.NUDGE, Phase.RETRACT, "SCENE"),
    ],
)
def test_fault_is_named(fault, phase, expected):
    assert failure(Inject(fault, phase, 2))[0] == expected


def test_single_noise_sample_does_not_stop():
    assert failure(Inject(Fault.FORCE_SPIKE, Phase.TRANSPORT, 1, 9)) == (None, 5)


def test_missing_observation_is_not_an_error_of_the_block():
    unknown = {f for f in Failure if f.unknown}
    assert unknown == {Failure.NO_IMAGE, Failure.HIDDEN, Failure.NO_FORCE, Failure.FORCE_STUCK}
    assert not any(f.unknown and f.retryable for f in Failure)
    assert {f for f in Failure if f.retryable} == {Failure.EMPTY, Failure.LOST}


# Odłożenie


def test_placement_uses_layer_height():
    goal = slot(4)
    world = World(CFG, [], CAMERA, placed=[replace(goal, x=goal.x + 2, yaw=1)], noise_mm=0)
    seen = verify(world.look().tracks, goal, CAMERA)
    assert (seen.dx_mm, seen.dy_mm, seen.turn_deg) == pytest.approx((2, 0, 1))
    assert seen.dz_mm is None and seen.fits(RULES)
    assert not replace(seen, dx_mm=3.1).fits(RULES)
    assert not replace(seen, turn_deg=-3.1).fits(RULES)
    assert not verify(world.look().tracks, goal, CAMERA, height=15).fits(RULES)  # klocek warstwę niżej
    assert verify([], goal, CAMERA) is None


def test_measured_height_is_used():
    _, _, report = run(measured_height=True)
    assert report["completed"] == 5 and all(p["dz_mm"] == 0 for p in report["placements"])


# Limity


def test_retries_are_limited():
    world, _, report = run(Inject(Fault.EMPTY, Phase.GRASP, 1, 99))
    assert report["failure"] == "LIMIT" and world.picks == RULES.per_block


def test_counter_follows_renumbered_block():
    a = Attempts(RULES, {3: 1}, 1)
    a.renumber({3: 7, 7: 3})
    assert a.blocks == {7: 1}
    with pytest.raises(Stopped, match="ID 7"):
        a.fail(7)
    a = Attempts(replace(RULES, total=3))
    a.fail(1)
    a.fail(2)
    with pytest.raises(Stopped, match="3 nieudanych"):
        a.fail(3)


@pytest.mark.parametrize("bad", [dict(per_block=0), dict(samples=2.5), dict(force_off=300), dict(age_s=float("nan"))])
def test_bad_rules(bad):
    with pytest.raises(ValueError):
        Rules(**bad)


def test_disabled_sensor_blocks_autonomy():
    cfg = replace(CFG, firmware=replace(CFG.firmware, fsr_threshold=0))
    with pytest.raises(ValueError, match="FSR"):
        Rules.of(cfg)


# Wznawianie


def interrupted(tmp_path, fault, phase, block=3):
    path = tmp_path / "zadanie.json"
    world, _, report = run(Inject(fault, phase, block), path=path)
    assert report["failure"]
    return world, Checkpoint.load(path), path


def again(world, path=None):
    """Ten sam stół po naprawie czujników i przeglądzie przez człowieka."""
    world.dead.clear()
    world.frozen = world.held = None
    world.gripped = False
    return Task(CFG, world, camera=CAMERA, path=path, planner=quick_plan)


def test_resume_after_failure(tmp_path):
    world, saved, path = interrupted(tmp_path, Fault.FORCE_DEAD, Phase.TRANSPORT)
    assert saved.holding and saved.placed == [1, 2] and saved.phase == "TRANSPORT" and saved.failure == "NO_FORCE"
    task = again(world, path)
    with pytest.raises(ValueError, match="szczękach"):
        task.resume(saved, confirmed=True)
    with pytest.raises(ValueError, match="potwierdź zajęte pola"):
        task.resume(saved, empty=True)
    task.resume(saved, confirmed=True, empty=True)
    report = task.run()
    assert report["completed"] == 5 and not truth(world, report)
    assert Checkpoint.load(path).placed == [1, 2, 3, 4, 5]


def test_resume_needs_new_image(tmp_path):
    world, saved, _ = interrupted(tmp_path, Fault.FROZEN, Phase.LIFT)
    old = world.frozen
    task = again(world)
    world.frozen = old
    with pytest.raises(Stopped) as error:
        task.resume(saved, confirmed=True, empty=True)
    assert error.value.failure is Failure.NO_IMAGE


def test_resume_rejects_tower_that_differs(tmp_path):
    world, saved, _ = interrupted(tmp_path, Fault.FORCE_DEAD, Phase.APPROACH)
    world.tower.pop()
    with pytest.raises(Stopped) as error:
        again(world).resume(saved, confirmed=True, empty=True)
    assert error.value.failure is Failure.HIDDEN


def test_resume_with_corrected_fields(tmp_path):
    world, saved, _ = interrupted(tmp_path, Fault.SHIFT, Phase.RELEASE)
    assert saved.placed == [1, 2]
    with pytest.raises(ValueError):  # przesunięty klocek leży na polu, którego nie ma w zapisie
        again(world).resume(saved, confirmed=True, empty=True)
    world.tower[-1] = replace(world.tower[-1], x=world.tower[-1].x - 6)
    task = again(world)
    task.resume(saved, fields=[1, 2, 3], confirmed=True, empty=True)
    report = task.run()
    assert report["completed"] == 5 and not truth(world, report)


def test_resume_keeps_the_limit(tmp_path):
    world, saved, _ = interrupted(tmp_path, Fault.FORCE_DEAD, Phase.APPROACH, 1)
    saved.failures, saved.total = {1: 1}, 1
    task = again(world)
    task.resume(saved, confirmed=True, empty=True)
    world.inject = [[Inject(Fault.EMPTY, Phase.GRASP), 9]]
    assert task.run()["failure"] == "LIMIT" and task.attempts.total == 2


def test_cancel_leaves_checkpoint(tmp_path):
    path = tmp_path / "a.json"
    world, task = setup(path=path)
    task.start()
    task.cancel = lambda: world.clock > 12
    with pytest.raises(InterruptedError):
        task.run()
    assert world.halted == 1 and Checkpoint.load(path).count == 5


@pytest.mark.parametrize(
    "change",
    [
        dict(version=2),
        dict(placed=[4]),
        dict(placed=[1, 1]),
        dict(placed=[1, 2, 3, 4, 5, 6]),
        dict(placed=["1"]),
        dict(holding="nie"),
        dict(phase="X"),
        dict(failure="X"),
        dict(base=[0, 0]),
        dict(failures={"1": -1}),
        dict(total=-1),
        dict(loose=[{"id": 1}]),
        dict(extra=1),
    ],
)
def test_bad_checkpoint(tmp_path, change):
    path = tmp_path / "a.json"
    Checkpoint([75, 25, 15], 5, [1, 2]).save(path)
    assert Checkpoint.load(path).placed == [1, 2]
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | change), encoding="utf-8")
    with pytest.raises(ValueError):
        Checkpoint.load(path)


def test_checkpoint_of_other_block():
    _, task = setup()
    with pytest.raises(ValueError, match="innych wymiarach"):
        task.resume(Checkpoint([60, 20, 12], 3), confirmed=True, empty=True)


# Prawdziwy planer i serie awarii


def test_real_planner_after_drop():
    from .scattered import plan_scattered

    world, _, report = run(Inject(Fault.DROP, Phase.TRANSPORT, 2), blocks=4, planner=plan_scattered)
    assert report["completed"] == 4 and report["failed_attempts"] == 1, report["failure_text"]
    assert not truth(world, report)


def test_no_false_report_in_random_faults():
    rows = list(autonomy_trials.random_trials(CFG, 300, 5))
    assert not [r for r in rows if r["niezgodnosci"]]
    assert {r["wynik"] for r in rows} >= {"UKOŃCZONE", "LIMIT", "LOST", "HIDDEN", "NO_FORCE"}


def test_report_files(tmp_path):
    lines, wrong = autonomy_trials.report(tmp_path, 10)
    assert not wrong and "0 z" in lines[-1]
    assert (tmp_path / "awarie.csv").exists() and (tmp_path / "losowe.csv").exists()

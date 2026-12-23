"""Debugger: praca krokowa, punkty kontrolne, porównanie, ślad w pliku i powtarzalność."""

import csv
from dataclasses import replace
import io
import json

from hypothesis import given, settings
from hypothesis import strategies as st
import pytest

from host.config import load_config

from .debugger import (
    BREAK,
    END,
    FAILED,
    MAX_POINTS,
    STEP,
    Debugger,
    Noisy,
    compare,
    prepare,
    read_jsonl,
    replay,
    write_csv,
    write_jsonl,
)
from .flow import MAIN, Program, Sensors, from_rows, run
from .test_flow import branch, chain, loop, programs, with_function

CFG = load_config()
CALLS = [dict(kat="60°", postoj="80 ms"), dict(kat="x", postoj="0,4 s")]


def setup(program, sensors=None, **options):
    return prepare(program, CFG.rest_angles, CFG, {}, Sensors(sensors), **options)


def session(program, *args, **options):
    return Debugger(setup(program, *args, **options), CFG)


def test_break_before_instruction():
    d = session(loop())
    d.breaks = {(MAIN, 4)}
    seen = []
    while (result := d.go()).reason == BREAK:
        assert d.next == (MAIN, 4) and result.entries[-1].step.block != 4
        seen.append(d.machine.stack[-1].env["x"])
    assert seen == [80, 90, 100] and result.reason == END and d.next is None
    with pytest.raises(ValueError):
        d.go()


def test_step_over_and_out():
    d = session(with_function(calls=CALLS))
    ops = [d.go("step").entries[-1].step.op for _ in range(2)]
    assert ops == ["Start", "Ustaw"] and d.next == (MAIN, 3)
    result = d.go("over")
    assert result.reason == STEP and d.next == (MAIN, 4) and len(result.entries) == 5
    d.go("step")
    d.go("step")
    assert d.next == ("Obrót", 2)
    d.go("out")
    assert d.next == (MAIN, 5)
    # Punkt przerwania w środku podprogramu zatrzymuje także przejście nad nim.
    d = session(with_function(calls=CALLS))
    d.breaks = {("Obrót", 3)}
    d.go("step"), d.go("step")
    assert d.go("over").reason == BREAK and d.next == ("Obrót", 3)


def test_variables_and_condition():
    d = session(with_function(calls=CALLS))
    for _ in range(4):
        d.go("step")
    assert d.variables() == [("Obrót", "kat", "60°"), ("Obrót", "postoj", "80 ms"), (MAIN, "x", "100°")]
    assert d.preview() == [("Kąt", "kat", "60°")]
    d = session(branch(), {"nacisk": [(0, 0), (0.5, 400)]})
    d.breaks = {(MAIN, 3)}
    d.go()
    assert d.preview() == [("Lewa strona", "@nacisk", "400 ADC"), ("Wynik", "@nacisk  ≥  250 ADC", "tak")]
    d = session(branch())
    d.breaks = {(MAIN, 3)}
    d.go()
    assert "nie ma jeszcze odczytu" in d.preview()[0][2] and d.preview()[-1][2] == "nieznany"
    result = d.go()
    assert result.reason == FAILED and result.error.block == 3 and d.next == (MAIN, 3)


def test_error_keeps_earlier_motion():
    program = Program({MAIN: chain(("Oś", dict(axis="1", angle="120°")), ("Warunek", dict(left="@nacisk", rel="≥", right="1 ADC")))})
    result = session(program).go()
    assert result.error and result.frames[-1][0][0] == 120 and len(result.entries) == 2


def test_checkpoints():
    d = session(with_function(calls=CALLS), {"nacisk": [(0, 300)]}, noise={"nacisk": 5}, seed=3)
    d.go("step"), d.go("step"), d.go("step")
    d.save("a")
    whole = list(d.finish())
    d.save("koniec")
    d.restore("a")
    assert len(d.trace) == 3 and d.next == ("Obrót", 1)
    assert d.finish() == whole
    d.restore("koniec")
    assert d.next is None
    for name in ("a", "", " "):
        with pytest.raises(ValueError):
            d.save(name)
    d.drop("a")
    for i in range(MAX_POINTS - 1):
        d.save(f"p{i}")
    with pytest.raises(ValueError, match="najwyżej"):
        d.save("za dużo")


@settings(max_examples=60, deadline=None)
@given(programs(), st.data())
def test_restore_from_any_place(rows, data):
    """Powrót do dowolnej chwili i praca krokowa dają ten sam ślad co zwykłe uruchomienie."""
    program = from_rows(rows)
    d = session(program)
    whole = list(d.finish())
    ended = d.error
    try:
        frames, steps = run(program, CFG, CFG.rest_angles)
        assert [e.step for e in whole] == steps and whole[-1].q == tuple(frames[-1][0] if frames else CFG.rest_angles)
    except ValueError as exc:
        assert str(exc) == str(ended)
    again = session(program)
    for _ in range(data.draw(st.integers(0, max(0, len(whole) - 1)))):
        again.go("step")
    again.save("p")
    again.finish()
    again.restore("p")
    assert again.finish() == whole


def test_compare_finds_first_difference():
    a = session(with_function(calls=CALLS)).finish()
    assert compare(a, a) is None
    for args, index in [
        (dict(kat="61°"), 4),
        (dict(postoj="120 ms"), 4),
    ]:
        b = session(with_function(calls=[CALLS[0] | args, CALLS[1]])).finish()
        found = compare(b, a)
        assert found.index == index and found.what.startswith("zmienna")
    found = compare(a[:4], a)
    assert found.index == 5 and found.left == "koniec śladu"
    moved = [*a[:-1], replace(a[-1], q=(a[-1].q[0] + 0.01, *a[-1].q[1:]))]
    assert compare(moved, a).what == "oś 1" and compare(moved, a).index == len(a)
    body = replace(a[0], bodies=((1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 1.0),))
    assert compare([body], [a[0]]).what == "liczba klocków"
    far = replace(body, bodies=((1.0, 2.0, 4.0, 0.0, 0.0, 0.0, 1.0),))
    turn = replace(body, bodies=((1.0, 2.0, 3.0, 0.0, 0.0, 0.1, 0.995),))
    flip = replace(body, bodies=((1.0, 2.0, 3.0, 0.0, 0.0, 0.0, -1.0),))  # ten sam obrót
    assert compare([far], [body]).what == "klocek 1" and "obrót" in compare([turn], [body]).what
    assert compare([flip], [body]) is None


def test_file_repeats_run():
    s = setup(branch(), {"nacisk": [(0, 255)]}, noise={"nacisk": 20}, seed=7)
    trace, reason = replay(s, CFG)
    raw = write_jsonl(s, trace, reason)
    assert len(raw.splitlines()) == len(trace) + 2
    again, rows, end = read_jsonl(raw)
    assert compare(rows, trace) is None and end == END
    fresh, reason = replay(again, CFG)
    assert fresh == trace and write_jsonl(again, fresh, reason) == raw
    # Inne ziarno daje inny odczyt.
    notes = {replay(replace(s, seed=k), CFG)[0][2].step.note for k in range(5)}
    assert len(notes) == 5


def test_only_used_clips_are_stored():
    clip = [list(CFG.rest_angles)] * 2
    program = Program({MAIN: chain(("Nagranie", dict(clip="A")))})
    s = prepare(program, CFG.rest_angles, CFG, {"A": clip, "B": clip}, Sensors())
    assert list(s.clips) == ["A"] and replay(read_jsonl(write_jsonl(s, *replay(s, CFG)))[0], CFG)[1] == END


def test_damaged_file():
    s = setup(loop())
    lines = write_jsonl(s, *replay(s, CFG)).splitlines()
    head = json.loads(lines[0])
    entry = json.loads(lines[1])
    bad = [
        "", "{", "[]\n[]", "\n".join(lines[:-1]), "[" * 100000,
        "\n".join([json.dumps(head | dict(version=2)), *lines[1:]]),
        "\n".join([json.dumps(head | dict(extra=1)), *lines[1:]]),
        "\n".join([json.dumps(head | dict(start=[1, 2])), *lines[1:]]),
        "\n".join([json.dumps(head | dict(seed=-1)), *lines[1:]]),
        "\n".join([json.dumps(head | dict(objects=[{"kind": "Kula"}])), *lines[1:]]),
        "\n".join([lines[0], json.dumps(entry | dict(q=["a"] * 6)), lines[-1]]),
        "\n".join([lines[0], json.dumps(entry | dict(env=5)), lines[-1]]),
        "\n".join([lines[0], json.dumps(entry | dict(function=5)), lines[-1]]),
    ]  # fmt: skip
    for raw in bad:
        with pytest.raises(ValueError):
            read_jsonl(raw)


def test_csv():
    program = with_function(calls=CALLS)
    program.rename("Obrót", "=1+1")
    rows = list(csv.reader(io.StringIO(write_csv(session(program).finish()).decode("utf-8-sig")), delimiter=";"))
    assert len(rows) == 14 and all(len(r) == len(rows[0]) for r in rows)
    assert rows[4][1] == "'=1+1" and rows[5][7] == "60" and rows[5][13] == "kat = 60, postoj = 80"


def test_noise():
    tracks = {"nacisk": [(0, 300)], "klocek": [(0, 1)]}
    s = Noisy(tracks, {"nacisk": 10}, 1)
    values = [s.at("nacisk", t * 0.04) for t in range(2000)]
    assert values == [Noisy(tracks, {"nacisk": 10}, 1).at("nacisk", t * 0.04) for t in range(2000)]
    assert sum(values) / 2000 == pytest.approx(300, abs=1) and s.at("klocek", 0) == 1
    assert max(Noisy({"nacisk": [(0, 1020)]}, {"nacisk": 100}).at("nacisk", t) for t in range(50)) == 1023
    for noise, seed in [({"klocek": 1}, 0), ({"nacisk": -1}, 0), ({"nacisk": float("nan")}, 0), ({}, 1.5), ({}, -1)]:
        with pytest.raises(ValueError):
            Noisy(tracks, noise, seed)

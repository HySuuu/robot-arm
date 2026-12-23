"""Program jako graf: zapis, jednostki, kontrola przed startem, wykonanie i zgodność z listą bloków."""

from dataclasses import replace
import json
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
import pytest

from host.config import load_config

from .blocks import compile_blocks
from .flow import (
    ANGLE,
    DT,
    FORCE,
    LENGTH,
    MAIN,
    MAX_VISITS,
    NUMBER,
    OPS,
    TIME,
    FlowError,
    Function,
    Machine,
    Program,
    Sensors,
    check,
    dumps,
    from_data,
    from_rows,
    loads,
    parse,
    run,
    to_data,
)

CFG = load_config()


def chain(*rows, params=None):
    """Podprogram z kolejnych bloków."""
    f = Function(dict(params or {}))
    last = f.start
    for op, args in rows:
        last = f.add(op, args, after=last).id
    return f


def texts(program, level="błąd", clips=()):
    return [p.text for p in check(program, CFG, clips) if p.level == level]


def go(program, **options):
    return run(program, CFG, CFG.rest_angles, **options)


# Wartości i jednostki


@pytest.mark.parametrize(
    "text,dim,number",
    [("30°", ANGLE, 30), ("0,5 s", TIME, 500), ("250ms", TIME, 250), ("2.5 cm", LENGTH, 25), ("-3", NUMBER, -3),
     ("1 rad", ANGLE, 57.29578), ("300 ADC", FORCE, 300), ("1e2 mm", LENGTH, 100)],
)  # fmt: skip
def test_units(text, dim, number):
    v = parse(text)
    assert v.dim == dim and v.number == pytest.approx(number)


@pytest.mark.parametrize("text", ["", "30 kg", "x+1", "1e9", "@brak", "3 0", "__import__('os')", "nan°", "1e999"])
def test_bad_value(text):
    with pytest.raises(ValueError):
        parse(text)


@pytest.mark.parametrize(
    "op,args,part",
    [
        ("Oś", dict(axis="1", angle="80"), "podaj jednostkę, np. 80°"),
        ("Oś", dict(axis="1", angle="80 mm"), "to kąt, a podano: długość"),
        ("Czekaj", dict(time="30°"), "to czas, a podano: kąt"),
        ("Rozwarcie", dict(gap="0,5 s"), "to długość, a podano: czas"),
        ("Powtórz", dict(count="3 s"), "to liczba, a podano: czas"),
        ("Warunek", dict(left="@nacisk", rel="≥", right="30 mm"), "nie można porównać"),
        ("Oś", dict(axis="7", angle="80°"), "numer osi"),
        ("Oś", dict(axis="2", angle="400°"), "dozwolone od"),
        ("Rozwarcie", dict(gap="5 m"), "rozwarcie od"),
        ("Powtórz", dict(count="101"), "od 0 do 100"),
        ("Powtórz", dict(count="2.5"), "od 0 do 100"),
        ("Czekaj", dict(time="0 s"), "dodatni"),
        ("Oś", dict(axis="1", angle="x"), "może nie mieć wartości"),
        ("Dodaj", dict(name="x", value="1"), "może nie mieć wartości"),
        ("Ustaw", dict(name="1x", value="1"), "nieprawidłowa nazwa"),
        ("Nagranie", dict(clip="brak"), "brak nagrania"),
        ("Wywołaj", dict(call="brak"), "nie ma podprogramu"),
        ("Wywołaj", dict(call=MAIN), "nie ma podprogramu"),
    ],
)
def test_error_blocks_start(op, args, part):
    program = Program({MAIN: chain((op, args))})
    assert any(part in t for t in texts(program)), texts(program)
    with pytest.raises(FlowError) as error:
        go(program)
    assert error.value.function == MAIN and error.value.block == 2


def test_variable_keeps_one_dimension():
    program = Program({MAIN: chain(("Ustaw", dict(name="x", value="10°")), ("Dodaj", dict(name="x", value="1 s")))})
    assert texts(program) == ["x to kąt, a wartość to czas"]
    program = Program({MAIN: chain(("Ustaw", dict(name="x", value="10°")), ("Ustaw", dict(name="y", value="x")),
                                   ("Czekaj", dict(time="y")))})  # fmt: skip
    assert texts(program) == ["Czas: potrzebna wielkość to czas, a podano: kąt"]


def test_variable_set_only_on_one_branch():
    f = chain(("Warunek", dict(left="@klocek", rel="≥", right="1")), ("Ustaw", dict(name="x", value="100°")))
    turn = f.add("Oś", dict(axis="1", angle="x"), after=3)
    f.blocks[2].other = turn.id
    assert texts(Program({MAIN: f})) == ["Kąt: zmienna x może nie mieć wartości"]
    f.blocks[2].other = None
    assert texts(Program({MAIN: f})) == []


# Warunki, pętle i podprogramy


def branch():
    f = chain(("Czekaj", dict(time="1 s")), ("Warunek", dict(left="@nacisk", rel="≥", right="250 ADC")))
    f.blocks[3].next = f.add("Zamknij").id
    f.blocks[3].other = f.add("Oś", dict(axis="1", angle="120°")).id
    return Program({MAIN: f})


def test_sensor_selects_branch():
    def ops(tracks):
        return [s.op for s in go(branch(), sensors=Sensors(tracks))[1]]

    assert ops({"nacisk": [(0, 0), (0.5, 400)]}) == ["Start", "Czekaj", "Warunek", "Zamknij"]
    assert ops({"nacisk": [(0, 0), (1.5, 400)]}) == ["Start", "Czekaj", "Warunek", "Oś"]  # nacisk przyszedł za późno
    with pytest.raises(FlowError, match="nie ma jeszcze odczytu"):
        ops({"nacisk": [(1.5, 400)]})


def test_bad_sensor():
    for tracks in ({"brak": []}, {"czas": [(0, 1)]}, {"nacisk": [(-1, 0)]}, {"nacisk": [(0, float("nan"))]}):
        with pytest.raises(ValueError):
            Sensors(tracks)


def loop(count="3"):
    f = chain(("Ustaw", dict(name="x", value="80°")), ("Powtórz", dict(count=count)))
    f.add("Dodaj", dict(name="x", value="10°"), after=3, port="other")
    f.add("Oś", dict(axis="1", angle="x"), after=3)
    return Program({MAIN: f})


@pytest.mark.parametrize("count", [0, 1, 3])
def test_loop_count(count):
    frames, trace = go(loop(str(count)))
    assert sum(s.op == "Dodaj" for s in trace) == count and frames[-1][0][0] == 80 + 10 * count


def test_nested_loop_restarts():
    f = Function()
    outer = f.add("Powtórz", dict(count="3"), after=1)
    inner = f.add("Powtórz", dict(count="2"), after=outer.id, port="other")
    f.add("Czekaj", dict(time="40 ms"), after=inner.id, port="other")
    frames, trace = go(Program({MAIN: f}))
    assert len(frames) == 6 and trace[-1].op == "Powtórz"


def test_loop_left_early_starts_again():
    """Wyjście warunkiem ze środka pętli nie zostawia starego licznika."""
    f = chain(("Ustaw", dict(name="n", value="0")), ("Powtórz", dict(count="2")))
    outer, inner = f.blocks[3], f.add("Powtórz", dict(count="5"), after=3, port="other")
    add = f.add("Dodaj", dict(name="n", value="1"), after=inner.id, port="other")
    leave = f.add("Warunek", dict(left="n", rel="≥", right="2"), after=add.id)
    leave.other, leave.next = inner.id, outer.id
    trace = go(Program({MAIN: f}))[1]
    assert [s.env["n"] for s in trace if s.op == "Dodaj"] == [1, 2, 3]


def test_endless_loops():
    f = chain(("Ustaw", dict(name="x", value="0")), ("Dodaj", dict(name="x", value="1")))
    f.blocks[3].next = 3
    assert texts(Program({MAIN: f})) == ["stąd program nigdy nie dojdzie do końca"]
    # Warunek daje wyjście, ale nigdy się nie spełnia.
    stop = f.add("Warunek", dict(left="x", rel="<", right="0"), after=3)
    stop.next, stop.other = None, 3
    program = Program({MAIN: f})
    assert texts(program) == []
    with pytest.raises(FlowError, match=f"{MAX_VISITS} obiegów"):
        go(program)


def test_counted_loops_may_exceed_cycle_limit():
    rows = [("Powtórz", "60"), ("Powtórz", "20"), ("Czekaj", "40"), ("Koniec", ""), ("Koniec", "")]
    assert len(go(from_rows(rows))[0]) == 1200 > MAX_VISITS


def with_function(**args):
    sub = chain(("Oś", dict(axis="1", angle="kat")), ("Czekaj", dict(time="postoj")), ("Ustaw", dict(name="x", value="1")),
                params=dict(kat=ANGLE, postoj=TIME))  # fmt: skip
    calls = [("Ustaw", dict(name="x", value="100°"))] + [("Wywołaj", dict(call="Obrót") | a) for a in args["calls"]]
    return Program({MAIN: chain(*calls, ("Oś", dict(axis="1", angle="x"))), "Obrót": sub})


def test_parameters_and_local_scope():
    program = with_function(calls=[dict(kat="60°", postoj="80 ms"), dict(kat="x", postoj="0,4 s")])
    frames, trace = go(program)
    turns = [s for s in trace if s.function == "Obrót" and s.op == "Oś"]
    assert [s.env["kat"] for s in turns] == [60, 100] and all(s.depth == 2 for s in turns)
    assert [s.frames for s in trace if s.op == "Czekaj"] == [2, 10]
    # x podprogramu to osobna zmienna innego wymiaru, więc x głównego się nie zmienia.
    assert trace[-1].env == {"x": 100} and frames[-1][0][0] == 100


@pytest.mark.parametrize(
    "args,part",
    [
        (dict(kat="60°"), "brak parametru postoj"),
        (dict(kat="60 s", postoj="1 s"), "kat: potrzebna wielkość to kąt"),
        (dict(kat="60°", postoj="1 s", z="1"), "zbędny parametr z"),
    ],
)
def test_call_arguments_are_checked(args, part):
    assert any(part in t for t in texts(with_function(calls=[args])))


def test_recursion_is_rejected():
    program = Program({MAIN: chain(("Wywołaj", dict(call="A"))), "A": chain(("Wywołaj", dict(call="B"))),
                       "B": chain(("Wywołaj", dict(call="A")))})  # fmt: skip
    assert texts(program) == ["podprogram wywołuje sam siebie"] * 2


# Martwy kod


def test_unreachable_blocks():
    program = branch()
    f = program.functions[MAIN]
    lone = f.add("Otwórz").id
    after = f.add("Zamknij", after=lone).id
    dead = {p.block for p in check(program, CFG) if p.text == "blok nigdy się nie wykona"}
    assert dead == {lone, after} and not texts(program)
    # Porównanie dwóch liczb zawsze daje ten sam wynik.
    f.blocks[3].args = dict(left="5", rel="≥", right="3")
    dead = {p.block for p in check(program, CFG) if p.text == "blok nigdy się nie wykona"}
    assert dead == {lone, after, f.blocks[3].other}
    program.functions["Zapas"] = chain(("Otwórz", {}))
    assert "nikt nie wywołuje tego podprogramu" in texts(program, "uwaga")


def test_loop_warnings():
    f = chain(("Powtórz", dict(count="3")))
    assert texts(Program({MAIN: f}), "uwaga") == ["pętla jest pusta"]
    f.blocks[2].other = f.add("Otwórz").id
    assert "wykona się raz" in texts(Program({MAIN: f}), "uwaga")[0]


# Edycja i zapis


def test_insert_and_drop_keep_connections():
    f = chain(("Otwórz", {}), ("Zamknij", {}))
    middle = f.add("Czekaj", after=2)
    assert f.blocks[2].next == middle.id and middle.next == 3
    f.drop(middle.id)
    assert f.blocks[2].next == 3
    with pytest.raises(ValueError):
        f.drop(1)
    f = loop().functions[MAIN]
    f.drop(4)  # jedyny blok wewnątrz pętli
    assert f.blocks[3].other == 3
    assert len(go(Program({MAIN: f}))[1]) == 7


def test_round_trip_and_rename():
    program = with_function(calls=[dict(kat="60°", postoj="80 ms")])
    again = loads(dumps(program))
    assert to_data(again) == to_data(program) and go(again) == go(program)
    program.rename("Obrót", "Skręt")
    assert program.functions[MAIN].blocks[3].args["call"] == "Skręt" and not texts(program)
    for bad in ("", MAIN, "x" * 41):
        with pytest.raises(ValueError):
            program.rename("Skręt", bad)


def broken():
    good = to_data(loop())
    block = good["functions"][0]["blocks"][1]

    def edit(**change):
        data = json.loads(json.dumps(good))
        data["functions"][0]["blocks"][1].update(change)
        return data

    yield from (edit(op="exec"), edit(id=1), edit(id="2"), edit(id=True), edit(next=99), edit(next=1), edit(x=float("inf")))
    yield from (edit(args={}), edit(args=dict(block["args"], z="1")), edit(args=dict(name=5, value="1")), edit(other=3))
    yield edit(args=dict(name="x", value="1" * 300))
    yield good | dict(version=2)
    yield good | dict(functions=[])
    yield good | dict(functions=good["functions"] * 2)
    yield good | dict(functions=[dict(good["functions"][0], name="Inny")])
    yield good | dict(functions=[dict(good["functions"][0], params=[dict(name="a", type=ANGLE)])])
    yield good | dict(functions=[dict(good["functions"][0], blocks=[])])
    yield from ([], None, 5, {}, "tekst")


@pytest.mark.parametrize("data", list(broken()), ids=lambda _: "")
def test_damaged_program(data):
    with pytest.raises(ValueError):
        from_data(data)


def test_damaged_text():
    for raw in ("", "[" * 100000, "{", "x" * 2_000_001):
        with pytest.raises(ValueError):
            loads(raw)


def test_schema_matches_program():
    """Opis JSON Schema dla innych narzędzi zna te same bloki co program."""
    path = Path(__file__).parents[1] / "docs/program_blokow.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    block = schema["$defs"]["blok"]["properties"]
    assert block["op"]["enum"] == list(OPS)
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema)
    for program in (loop(), branch(), with_function(calls=[dict(kat="60°", postoj="80 ms")])):
        validator.validate(to_data(program))
    assert not validator.is_valid(to_data(loop()) | dict(version=2))


# Interpreter krok po kroku


def test_state_can_be_restored():
    program = with_function(calls=[dict(kat="60°", postoj="80 ms"), dict(kat="x", postoj="0,4 s")])
    frames, trace = go(program)
    m = Machine(program, CFG, CFG.rest_angles)
    for _ in range(6):
        m.step()
    saved = m.snapshot()
    first = [m.step() for _ in range(4)]
    m.restore(saved)
    assert [m.step() for _ in range(4)] == first
    assert [s for s, _ in first] == trace[6:10]
    while not m.done:
        m.step()
    assert m.ticks == len(frames) and m.now == pytest.approx(len(frames) * DT)
    with pytest.raises(ValueError):
        m.step()


def test_failed_step_leaves_state():
    f = chain(("Ustaw", dict(name="x", value="170°")), ("Dodaj", dict(name="x", value="60°")), ("Oś", dict(axis="1", angle="x")))
    m = Machine(Program({MAIN: f}), CFG, CFG.rest_angles)
    for _ in range(3):
        m.step()
    before = m.snapshot()
    with pytest.raises(FlowError, match="zakresy osi") as error:
        m.step()
    assert error.value.block == 4 and m.snapshot() == before


# Zgodność z listą bloków

LESSON = [
    ("Ustaw", "x 80"), ("Powtórz", "3"), ("Dodaj", "x 10"), ("Jeśli ≥", "x 100"), ("Oś", "1 x"), ("Koniec", ""),
    ("Koniec", ""), ("Czekaj", "80"),
]  # fmt: skip


def test_same_frames_as_block_list():
    clip = [[90, 75, 110, 90, 90, 90], [92, 75, 110, 90, 90, 90], [94, 75, 110, 90, 90, 90]]
    rows = [*LESSON, ("Otwórz", ""), ("Nagranie", "Ruch 1"), ("Zamknij", ""), ("Startowa", ""),
            ("Pozycja", "100 80 100 90 90 80"), ("Powtórz", "2"), ("Koniec", "")]  # fmt: skip
    old = compile_blocks(CFG, CFG.rest_angles, rows, {"Ruch 1": clip})
    new, trace = go(from_rows(rows), clips={"Ruch 1": clip})
    assert new == old
    assert [s.op for s in trace if s.op == "Oś"] == ["Oś"] * 2


def programs():
    number = st.integers(60, 110).map(str)
    leaf = st.one_of(
        st.sampled_from([("Startowa", ""), ("Otwórz", ""), ("Zamknij", "")]),
        st.tuples(st.just("Oś"), st.builds("{} {}".format, st.integers(1, 6), st.one_of(number, st.just("x")))),
        st.tuples(st.just("Czekaj"), st.one_of(st.integers(1, 200).map(str), st.just("t"))),
        st.tuples(st.just("Ustaw"), number.map("x {}".format)),
        st.tuples(st.just("Dodaj"), st.integers(-3, 3).map("x {}".format)),
        st.tuples(st.just("Dodaj"), st.integers(0, 90).map("t {}".format)),
        st.tuples(st.just("Dodaj"), st.just("n 1")),
    ).map(lambda row: [row])

    def nest(inner):
        body = st.lists(inner, max_size=4).map(lambda parts: [r for p in parts for r in p])
        head = st.one_of(
            st.tuples(st.just("Powtórz"), st.one_of(st.integers(0, 3).map(str), st.just("k"))),
            st.tuples(st.just("Jeśli ≥"), st.one_of(number.map("x {}".format), st.integers(0, 4).map("n {}".format))),
        )
        return st.builds(lambda h, b: [h, *b, ("Koniec", "")], head, body)

    start = [("Ustaw", "x 90"), ("Ustaw", "t 80"), ("Ustaw", "n 0"), ("Ustaw", "k 2")]
    return st.lists(st.recursive(leaf, nest, max_leaves=8), min_size=1, max_size=5).map(
        lambda parts: start + [r for p in parts for r in p]
    )


@settings(max_examples=200, deadline=None)
@given(programs())
def test_random_programs_match_block_list(rows):
    """Ten sam wynik albo błąd w obu interpreterach."""
    try:
        old = compile_blocks(CFG, CFG.rest_angles, rows, {})
    except ValueError:
        old = None
    program = from_rows(rows)
    try:
        new = go(program)[0]
    except FlowError:
        new = None
    assert new == old


def graphs():
    """Dowolnie połączone bloki, także z pętlami bez wyjścia i nieużywanymi fragmentami."""
    pick = st.sampled_from
    change = pick([("x", "90°"), ("x", "5°"), ("y", "40 ms"), ("y", "@czas"), ("x", "y")])
    compare = pick([("x", "100°"), ("@klocek", "1"), ("@nacisk", "300 ADC"), ("y", "@czas"), ("2", "1"), ("x", "y")])
    args = {
        "Oś": pick(["90°", "x", "40 ms"]).map(lambda v: dict(axis="1", angle=v)),
        "Czekaj": pick(["40 ms", "y"]).map(lambda v: dict(time=v)),
        "Ustaw": change.map(lambda v: dict(name=v[0], value=v[1])),
        "Dodaj": change.map(lambda v: dict(name=v[0], value=v[1])),
        "Warunek": st.tuples(compare, pick(["≥", "<"])).map(lambda v: dict(left=v[0][0], rel=v[1], right=v[0][1])),
        "Powtórz": pick(["0", "2", "3"]).map(lambda v: dict(count=v)),
        "Otwórz": st.just({}),
    }

    @st.composite
    def build(draw):
        n = draw(st.integers(1, 9))
        f, link = Function(), st.one_of(st.none(), st.integers(2, n + 1))
        for _ in range(n):
            op = draw(st.sampled_from(list(args)))
            f.add(op, draw(args[op]))
        for b in f.blocks.values():
            b.next = draw(link) if b.op != "Start" else 2
            if len(OPS[b.op].ports) == 2:
                b.other = draw(link)
        return Program({MAIN: f})

    return build()


@settings(max_examples=400, deadline=None)
@given(graphs(), st.integers(0, 1), st.integers(0, 600))
def test_random_graphs(program, brick, force):
    """Program bez błędów kontroli kończy się albo zatrzymuje na limicie. Martwy blok nigdy się nie wykonuje."""
    found = check(program, CFG)
    if any(p.level == "błąd" for p in found):
        return
    dead = {p.block for p in found if p.text == "blok nigdy się nie wykona"}
    m = Machine(program, CFG, CFG.rest_angles, sensors=Sensors({"klocek": [(0, brick)], "nacisk": [(0, force)]}))
    try:
        while not m.done:
            assert m.step()[0].block not in dead
    except FlowError as error:
        assert any(t in str(error) for t in ("obiegów", "Limit", "zakresy osi", "powtórzeń")), error


def test_conversion_errors():
    for rows, part in [
        ([("Koniec", "")], "Zbędny"),
        ([("Powtórz", "2")], "Brak bloku"),
        ([("Oś", "1")], "parametry"),
        ([("Ustaw", "x 90"), ("Oś", "1 x"), ("Czekaj", "x")], "kąt"),
    ]:
        with pytest.raises(ValueError, match=part):
            from_rows(rows)
    program = from_rows([("Ustaw", "a 90"), ("Ustaw", "b a"), ("Oś", "1 b")])
    assert program.functions[MAIN].blocks[2].args["value"] == "90°"


def test_layout_has_no_overlaps():
    f = from_rows(LESSON).functions[MAIN]
    f.add("Otwórz")  # niepodłączony
    f.arrange()
    places = [(b.x, b.y) for b in f.blocks.values()]
    assert len(set(places)) == len(places)
    assert replace(f.blocks[1]).x == 0

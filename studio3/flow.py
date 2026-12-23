"""Program jako graf bloków: zapis, jednostki, kontrola przed startem i interpreter krok po kroku. Bez Qt.

Interpreter nie wykonuje wyrażeń Pythona i nie zna sprzętu. Wynikiem są klatki ruchu dla symulatora.
"""

from collections import deque
import copy
from dataclasses import dataclass, field
import json
from math import ceil, isfinite
import re

from host.motion.mapping import gripper_mm_to_deg

from .trajectory import check_pose, segment

FORMAT, VERSION = "robotarm-program", 1
MAIN = "Główny"
DT = 0.04
MAX_BLOCKS = 500
MAX_FUNCTIONS = 30
MAX_STEPS = 10000
MAX_FRAMES = 15000  # 10 minut
MAX_VISITS = 1000  # wejścia do jednego bloku w jednym wywołaniu
MAX_REPEAT = 100

ANGLE, LENGTH, TIME, NUMBER, FORCE = "kąt", "długość", "czas", "liczba", "nacisk"
# Jednostka → wymiar i mnożnik do jednostki wewnętrznej: °, mm, ms, 1, ADC.
UNITS = {
    "°": (ANGLE, 1.0), "deg": (ANGLE, 1.0), "rad": (ANGLE, 57.29577951308232),
    "mm": (LENGTH, 1.0), "cm": (LENGTH, 10.0), "m": (LENGTH, 1000.0),
    "ms": (TIME, 1.0), "s": (TIME, 1000.0),
    "ADC": (FORCE, 1.0), "": (NUMBER, 1.0),
}  # fmt: skip
UNIT = {ANGLE: "°", LENGTH: " mm", TIME: " ms", NUMBER: "", FORCE: " ADC"}
SENSORS = {"nacisk": FORCE, "odległość": LENGTH, "klocek": NUMBER, "czas": TIME}
RELATIONS = {
    "≥": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "≤": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
}
AXES = tuple("123456")
LITERAL = re.compile(r"([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?)\s*(°|[A-Za-z]*)")

NAME, ANY, RELATION, AXIS, CLIP, CALL = "zmienna", "wartość", "relacja", "oś", "nagranie", "podprogram"


@dataclass(frozen=True)
class Spec:
    """Opis rodzaju bloku. fields to (klucz, podpis, rodzaj, wartość domyślna)."""

    fields: tuple = ()
    ports: tuple = ("dalej",)
    group: str = "ruch"


OPS = {
    "Start": Spec(group="start"),
    "Startowa": Spec(),
    "Otwórz": Spec(),
    "Zamknij": Spec(),
    "Rozwarcie": Spec((("gap", "Rozwarcie szczęk", LENGTH, "30 mm"),)),
    "Pozycja": Spec(tuple((f"q{i}", f"Oś {i}", ANGLE, "90°") for i in range(1, 7))),
    "Oś": Spec((("axis", "Numer osi", AXIS, "1"), ("angle", "Kąt", ANGLE, "90°"))),
    "Czekaj": Spec((("time", "Czas", TIME, "500 ms"),)),
    "Nagranie": Spec((("clip", "Nagranie", CLIP, ""),)),
    "Ustaw": Spec((("name", "Zmienna", NAME, "x"), ("value", "Wartość", ANY, "80°")), group="dane"),
    "Dodaj": Spec((("name", "Zmienna", NAME, "x"), ("value", "Wartość", ANY, "10°")), group="dane"),
    "Warunek": Spec(
        (("left", "Lewa strona", ANY, "@nacisk"), ("rel", "Relacja", RELATION, "≥"),
         ("right", "Prawa strona", ANY, "250 ADC")),
        ("tak", "nie"), "sterowanie"),
    "Powtórz": Spec((("count", "Liczba powtórzeń", NUMBER, "3"),), ("dalej", "pętla"), "sterowanie"),
    "Wywołaj": Spec((("call", "Podprogram", CALL, ""),), group="podprogram"),
}  # fmt: skip


# Wartości


@dataclass(frozen=True)
class Value:
    """Liczba w jednostce wewnętrznej, zmienna albo czujnik."""

    kind: str  # liczba | zmienna | czujnik
    dim: str | None = None
    number: float = 0.0
    name: str = ""


def parse(text):
    text = text.strip()
    if text.startswith("@"):
        if text[1:] not in SENSORS:
            raise ValueError(f"Nieznany czujnik „{text[1:]}”. Dostępne: {', '.join(SENSORS)}")
        return Value("czujnik", SENSORS[text[1:]], name=text[1:])
    if found := LITERAL.fullmatch(text):
        number, unit = float(found[1].replace(",", ".")), found[2]
        if unit not in UNITS:
            raise ValueError(f"Nieznana jednostka „{unit}”")
        dim, factor = UNITS[unit]
        number *= factor
        if not isfinite(number) or abs(number) > 1e6:
            raise ValueError("Liczba poza zakresem")
        return Value("liczba", dim, number)
    if text.isidentifier():
        return Value("zmienna", name=text)
    raise ValueError(f"Wpisz liczbę z jednostką, nazwę zmiennej albo @czujnik: „{text}”")


def show(value, dim):
    return f"{value:g}{UNIT[dim]}"


# Program


@dataclass
class Block:
    id: int
    op: str
    args: dict = field(default_factory=dict)
    x: float = 0.0
    y: float = 0.0
    next: int | None = None
    other: int | None = None  # „nie” warunku albo wnętrze pętli

    def text(self):
        if self.op == "Wywołaj":
            rest = ", ".join(f"{k} = {v}" for k, v in self.args.items() if k != "call")
            return self.args.get("call", "") + (f" ({rest})" if rest else "")
        if self.op == "Pozycja":
            return "  ".join(self.args.get(f"q{i}", "").replace("°", "") for i in range(1, 7)) + " °"
        if self.op in ("Ustaw", "Dodaj"):
            return f"{self.args.get('name', '')} {'=' if self.op == 'Ustaw' else '+'} {self.args.get('value', '')}"
        if self.op == "Oś":
            return f"{self.args.get('axis', '')} → {self.args.get('angle', '')}"
        return "  ".join(str(v) for v in self.args.values())


@dataclass
class Function:
    params: dict = field(default_factory=dict)  # nazwa → wymiar
    blocks: dict = field(default_factory=lambda: {1: Block(1, "Start")})

    @property
    def start(self):
        return next(b.id for b in self.blocks.values() if b.op == "Start")

    def add(self, op, args=None, after=None, port="next", x=0.0, y=0.0):
        """Nowy blok, opcjonalnie wpięty za istniejącym. Dotychczasowy ciąg dalszy zostaje za nowym."""
        spec = OPS[op]
        b = Block(max(self.blocks) + 1, op, {k: d for k, _, _, d in spec.fields} | dict(args or {}), x, y)
        self.blocks[b.id] = b
        if after is not None:
            before = self.blocks[after]
            old = getattr(before, port)
            setattr(before, port, b.id)
            if old is not None:
                b.next = old
            elif before.op == "Powtórz" and port == "other":
                b.next = before.id  # wnętrze pętli wraca do jej początku
        return b

    def drop(self, key):
        """Usuwa blok i łączy jego poprzedniki z następnikiem."""
        b = self.blocks[key]
        if b.op == "Start":
            raise ValueError("Bloku Start nie można usunąć")
        del self.blocks[key]
        follow = b.next if b.next != key else None
        for other in self.blocks.values():
            for port in ("next", "other"):
                if getattr(other, port) == key:
                    setattr(other, port, follow)

    def arrange(self, dx=230.0, dy=84.0):
        """Układa bloki z góry na dół. Gałęzie „nie” i wnętrza pętli idą w prawo."""
        row, seen = 0, set()
        todo = [(self.start, 0)]
        while todo:
            key, column = todo.pop()
            while key is not None and key not in seen:
                seen.add(key)
                b = self.blocks[key]
                b.x, b.y = column * dx, row * dy
                row += 1
                if b.op == "Powtórz":
                    todo.append((b.next, column))
                    key, column = b.other, column + 1
                else:
                    if b.other is not None:
                        todo.append((b.other, column + 1))
                    key = b.next
        for b in self.blocks.values():
            if b.id not in seen:
                b.x, b.y = -dx, row * dy
                row += 1


@dataclass
class Program:
    functions: dict = field(default_factory=lambda: {MAIN: Function()})

    @property
    def empty(self):
        return len(self.functions) == 1 and len(self.functions[MAIN].blocks) == 1

    def rename(self, old, new):
        new = new.strip()
        if old == MAIN:
            raise ValueError("Głównego programu nie można zmienić")
        check_name(new, self.functions)
        self.functions = {new if k == old else k: f for k, f in self.functions.items()}
        for f in self.functions.values():
            for b in f.blocks.values():
                if b.op == "Wywołaj" and b.args.get("call") == old:
                    b.args["call"] = new

    def set_params(self, name, params):
        """Zmienia parametry i dopasowuje do nich wszystkie wywołania."""
        if name == MAIN:
            raise ValueError("Główny program nie ma parametrów")
        for key, dim in params.items():
            if not key.isidentifier() or key == "call" or dim not in UNIT:
                raise ValueError(f"Nieprawidłowa nazwa parametru „{key}”")
        self.functions[name].params = dict(params)
        for f in self.functions.values():
            for b in f.blocks.values():
                if b.op == "Wywołaj" and b.args["call"] == name:
                    b.args = call_args(self, name, b.args)


def call_args(program, name, old=()):
    """Parametry bloku Wywołaj. Wpisane wartości zostają, nowe dostają zero w swojej jednostce."""
    f = program.functions.get(name)
    old = dict(old)
    return {"call": name} | {k: old.get(k, show(0, dim)) for k, dim in (f.params if f else {}).items()}


def check_name(name, used=()):
    if not isinstance(name, str) or not 0 < len(name) <= 40 or name != name.strip():
        raise ValueError("Nazwa podprogramu musi mieć od 1 do 40 znaków")
    if name in used:
        raise ValueError(f"Nazwa „{name}” jest zajęta")


def to_data(program):
    functions = []
    for name, f in program.functions.items():
        rows = []
        for b in f.blocks.values():
            row = dict(id=b.id, op=b.op, args=dict(b.args), x=round(b.x, 1), y=round(b.y, 1), next=b.next)
            if len(OPS[b.op].ports) == 2:
                row["other"] = b.other
            rows.append(row)
        functions.append(dict(name=name, params=[dict(name=k, type=v) for k, v in f.params.items()], blocks=rows))
    return dict(format=FORMAT, version=VERSION, functions=functions)


def _whole(value):
    return type(value) is int and 0 < value < 1_000_000


def from_data(data):
    """Odczyt ze ścisłą kontrolą kształtu. Sens programu sprawdza check()."""
    try:
        if data["format"] != FORMAT or data["version"] != VERSION or set(data) != {"format", "version", "functions"}:
            raise ValueError("Wymagany program bloków w wersji 1")
        if not 0 < len(data["functions"]) <= MAX_FUNCTIONS:
            raise ValueError(f"Dozwolone od 1 do {MAX_FUNCTIONS} podprogramów")
        functions = {}
        for item in data["functions"]:
            if set(item) != {"name", "params", "blocks"}:
                raise ValueError("Nieznane pola podprogramu")
            check_name(item["name"], functions)
            params = {}
            for p in item["params"]:
                if set(p) != {"name", "type"} or p["type"] not in UNIT or not p["name"].isidentifier() or p["name"] == "call":
                    raise ValueError("Błędny parametr podprogramu")
                if p["name"] in params:
                    raise ValueError(f"Parametr {p['name']} występuje dwa razy")
                params[p["name"]] = p["type"]
            blocks = {}
            for row in item["blocks"]:
                b = _block(row)
                if b.id in blocks:
                    raise ValueError(f"Powtórzony numer bloku {b.id}")
                blocks[b.id] = b
            if sum(b.op == "Start" for b in blocks.values()) != 1:
                raise ValueError("Podprogram musi mieć jeden blok Start")
            for b in blocks.values():
                for target in (b.next, b.other):
                    if target is not None and (target not in blocks or blocks[target].op == "Start"):
                        raise ValueError(f"Blok {b.id} prowadzi do niewłaściwego bloku")
            functions[item["name"]] = Function(params, blocks)
        if next(iter(functions)) != MAIN:
            raise ValueError(f"Pierwszy musi być podprogram {MAIN}")
        if functions[MAIN].params:
            raise ValueError("Główny program nie ma parametrów")
        if sum(len(f.blocks) for f in functions.values()) > MAX_BLOCKS:
            raise ValueError(f"Dozwolone najwyżej {MAX_BLOCKS} bloków")
        return Program(functions)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Uszkodzony program bloków") from exc


def _block(row):
    op = row["op"]
    if op not in OPS:
        raise ValueError(f"Nieznany blok: {op}")
    wanted = {"id", "op", "args", "x", "y", "next"} | ({"other"} if len(OPS[op].ports) == 2 else set())
    args = row["args"]
    if set(row) != wanted or not _whole(row["id"]) or not isinstance(args, dict):
        raise ValueError("Błędne pola bloku")
    if any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 200 for k, v in args.items()):
        raise ValueError(f"Błędne parametry bloku {row['id']}")
    keys = {k for k, *_ in OPS[op].fields}
    if not keys <= set(args) or op != "Wywołaj" and set(args) != keys:
        raise ValueError(f"Błędne parametry bloku {row['id']}")
    for v in (row["x"], row["y"]):
        if type(v) not in (int, float) or not isfinite(v) or abs(v) > 1e5:
            raise ValueError(f"Błędne położenie bloku {row['id']}")
    for v in (row["next"], row.get("other")):
        if v is not None and not _whole(v):
            raise ValueError(f"Błędne połączenie bloku {row['id']}")
    return Block(row["id"], op, dict(args), row["x"], row["y"], row["next"], row.get("other"))


def dumps(program):
    return json.dumps(to_data(program), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def loads(raw):
    if len(raw) > 2_000_000:
        raise ValueError("Program przekracza 2 MB")
    try:
        return from_data(json.loads(raw))
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Uszkodzony program bloków") from exc


# Graf


def ports(b):
    """Połączenia, którymi program może pójść. Porównanie dwóch liczb ma tylko jedną drogę."""
    if b.op == "Warunek":
        try:
            left, right = parse(b.args["left"]), parse(b.args["right"])
            if left.kind == right.kind == "liczba" and left.dim == right.dim:
                return [b.next if RELATIONS[b.args["rel"]](left.number, right.number) else b.other]
        except (ValueError, KeyError):
            pass
        return [b.next, b.other]
    if b.op == "Powtórz":
        try:
            count = parse(b.args["count"])
            if count.kind == "liczba" and count.number == 0:
                return [b.next]
        except ValueError:
            pass
        return [b.next, b.other]
    return [b.next]


def reachable(function, start=None, without=None):
    """Bloki osiągalne od start, bez przechodzenia przez blok without."""
    seen, todo = set(), deque([function.start if start is None else start])
    while todo:
        key = todo.popleft()
        if key is None or key in seen or key == without:
            continue
        seen.add(key)
        todo.extend(ports(function.blocks[key]))
    return seen


def finishing(function, live):
    """Bloki, z których da się dojść do końca podprogramu."""
    back = {key: set() for key in live}
    done = deque()
    for key in live:
        for target in ports(function.blocks[key]):
            if target is None:
                done.append(key)
            elif target in back:
                back[target].add(key)
    seen = set()
    while done:
        key = done.popleft()
        if key not in seen:
            seen.add(key)
            done.extend(back[key])
    return seen


# Kontrola przed startem


@dataclass(frozen=True)
class Problem:
    level: str  # błąd | uwaga
    function: str
    block: int | None
    text: str

    def __str__(self):
        where = f"{self.function}, blok {self.block}" if self.block else self.function
        return f"{self.level.capitalize()} • {where} • {self.text}"


def variables(function):
    """Wymiar każdej zmiennej. Zwraca też bloki, które nadają jej inny wymiar."""
    types, clash = dict(function.params), []
    changed = True
    while changed:
        changed = False
        for b in function.blocks.values():
            if b.op != "Ustaw" or b.args["name"] in types:
                continue
            try:
                v = parse(b.args["value"])
            except ValueError:
                continue
            dim = v.dim or types.get(v.name)
            if dim:
                types[b.args["name"]] = dim
                changed = True
    for b in function.blocks.values():
        if b.op in ("Ustaw", "Dodaj") and b.args["name"] in types:
            try:
                v = parse(b.args["value"])
            except ValueError:
                continue
            dim = v.dim or types.get(v.name)
            if dim and dim != types[b.args["name"]]:
                clash.append((b.id, f"{b.args['name']} to {types[b.args['name']]}, a wartość to {dim}"))
    return types, clash


def assigned(function, live):
    """Zmienne, które na pewno mają wartość przed każdym blokiem."""
    every = {b.args["name"] for b in function.blocks.values() if b.op == "Ustaw"} | set(function.params)
    known = {key: set(every) for key in live}
    known[function.start] = set(function.params)
    todo = deque([function.start])
    visited = set()
    while todo:
        key = todo.popleft()
        visited.add(key)
        b = function.blocks[key]
        out = known[key] | ({b.args["name"]} if b.op == "Ustaw" else set())
        for target in ports(b):
            if target is not None and (target not in visited or not known[target] <= out):
                known[target] &= out
                todo.append(target)
    return known


def used(function, b, program):
    """Pary (podpis, tekst wartości, wymagany wymiar albo None)."""
    rows = [(label, b.args[key], None if kind == ANY else kind) for key, label, kind, _ in OPS[b.op].fields
            if kind in UNIT or kind == ANY]  # fmt: skip
    if b.op == "Wywołaj" and b.args["call"] in program.functions:
        params = program.functions[b.args["call"]].params
        rows += [(k, b.args[k], dim) for k, dim in params.items() if k in b.args]
    return rows


def check(program, cfg, clips=()):
    """Wszystkie błędy i uwagi. Program z błędem nie startuje."""
    result = []
    for name, f in program.functions.items():
        def tell(level, block, text, name=name):
            result.append(Problem(level, name, block, text))

        live = reachable(f)
        for key in f.blocks:
            if key not in live:
                tell("uwaga", key, "blok nigdy się nie wykona")
        stuck = live - finishing(f, live)
        if stuck:
            tell("błąd", min(stuck), "stąd program nigdy nie dojdzie do końca")
        types, clash = variables(f)
        for key, text in clash:
            tell("błąd", key, text)
        known = assigned(f, live)
        for key, b in f.blocks.items():
            _names(b, f, program, clips, tell)
            sizes = {}
            for label, text, need in used(f, b, program):
                try:
                    v = parse(text)
                except ValueError as exc:
                    tell("błąd", key, f"{label}: {exc}")
                    continue
                if v.kind == "zmienna" and (v.name not in types or key in live and v.name not in known[key]):
                    tell("błąd", key, f"{label}: zmienna {v.name} może nie mieć wartości")
                    continue
                dim = sizes[label] = v.dim or types[v.name]
                if need and dim != need:
                    hint = f", podaj jednostkę, np. {show(v.number, need)}" if dim == NUMBER and v.kind == "liczba" else ""
                    tell("błąd", key, f"{label}: potrzebna wielkość to {need}, a podano: {dim}{hint}")
                elif v.kind == "liczba":
                    _range(b, label, v.number, cfg, tell)
            if b.op == "Warunek" and len(set(sizes.values())) > 1:
                tell("błąd", key, "nie można porównać: " + " i ".join(sizes.values()))
            if b.op == "Dodaj":
                name_ = b.args["name"]
                if name_ not in types or key in live and name_ not in known[key]:
                    tell("błąd", key, f"zmienna {name_} może nie mieć wartości")
            if b.op == "Powtórz" and key in live:
                if b.other is None:
                    tell("uwaga", key, "pętla jest pusta")
                elif key not in reachable_back(f, b):
                    tell("uwaga", key, "wnętrze pętli nie wraca do jej początku, więc wykona się raz")
    result.extend(_cycles(program))
    order = {"błąd": 0, "uwaga": 1}
    return sorted(result, key=lambda p: order[p.level])


def reachable_back(function, loop):
    """Bloki, do których prowadzi wnętrze pętli, razem z jej początkiem, jeśli do niego wraca."""
    inside = reachable(function, loop.other, without=loop.id)
    back = loop.other == loop.id or any(loop.id in ports(function.blocks[k]) for k in inside)
    return inside | ({loop.id} if back else set())


def _names(b, function, program, clips, tell):
    a = b.args
    if b.op in ("Ustaw", "Dodaj") and not a["name"].isidentifier():
        tell("błąd", b.id, f"nieprawidłowa nazwa zmiennej „{a['name']}”")
    if b.op == "Warunek" and a["rel"] not in RELATIONS:
        tell("błąd", b.id, f"nieznana relacja „{a['rel']}”")
    if b.op == "Oś" and a["axis"] not in AXES:
        tell("błąd", b.id, "numer osi od 1 do 6")
    if b.op == "Nagranie" and a["clip"] not in clips:
        tell("błąd", b.id, f"brak nagrania „{a['clip']}”")
    if b.op == "Wywołaj":
        target = program.functions.get(a["call"])
        if target is None or a["call"] == MAIN:
            tell("błąd", b.id, f"nie ma podprogramu „{a['call']}”")
            return
        given = set(a) - {"call"}
        if missing := [k for k in target.params if k not in given]:
            tell("błąd", b.id, "brak parametru " + ", ".join(missing))
        if extra := sorted(given - set(target.params)):
            tell("błąd", b.id, "zbędny parametr " + ", ".join(extra))


def _range(b, label, number, cfg, tell):
    """Zakresy znane przed startem. Zmienne sprawdza interpreter."""
    if b.op == "Powtórz" and not (float(number).is_integer() and 0 <= number <= MAX_REPEAT):
        tell("błąd", b.id, f"liczba powtórzeń od 0 do {MAX_REPEAT}")
    if b.op in ("Oś", "Pozycja"):
        axis = b.args["axis"] if b.op == "Oś" else label[-1]
        if axis in AXES:
            j = cfg.joints[int(axis) - 1]
            if not j.min_deg <= number <= j.max_deg:
                tell("błąd", b.id, f"oś {axis}: dozwolone od {j.min_deg:g}° do {j.max_deg:g}°")
    if b.op == "Rozwarcie" and not cfg.gripper.w_min <= number <= cfg.gripper.w_max:
        tell("błąd", b.id, f"rozwarcie od {cfg.gripper.w_min:g} do {cfg.gripper.w_max:g} mm")
    if b.op == "Czekaj" and number <= 0:
        tell("błąd", b.id, "czas musi być dodatni")


def _cycles(program):
    """Podprogram nie może wywołać samego siebie, także pośrednio."""
    calls = {
        name: {b.args["call"] for b in f.blocks.values() if b.op == "Wywołaj"} & set(program.functions)
        for name, f in program.functions.items()
    }
    result = []
    for name in calls:
        seen, todo = set(), list(calls[name])
        while todo:
            item = todo.pop()
            if item not in seen:
                seen.add(item)
                todo.extend(calls[item])
        if name in seen:
            result.append(Problem("błąd", name, None, "podprogram wywołuje sam siebie"))
        elif name != MAIN and not any(name in c for c in calls.values()):
            result.append(Problem("uwaga", name, None, "nikt nie wywołuje tego podprogramu"))
    return result


# Symulowane czujniki


class Sensors:
    """Przebiegi w czasie programu: czujnik → [(sekunda, wartość)]. Wartość trwa do następnego wpisu."""

    def __init__(self, tracks=None):
        self.tracks = {}
        for name, rows in (tracks or {}).items():
            if name not in SENSORS or name == "czas":
                raise ValueError(f"Nieznany czujnik „{name}”")
            rows = sorted((float(t), float(v)) for t, v in rows)
            if any(not isfinite(t) or not isfinite(v) or t < 0 or abs(v) > 1e6 for t, v in rows):
                raise ValueError(f"Błędny przebieg czujnika {name}")
            self.tracks[name] = rows

    def at(self, name, seconds):
        if name == "czas":
            return seconds * 1000
        found = [v for t, v in self.tracks.get(name, ()) if t <= seconds + 1e-9]
        if not found:
            raise ValueError(f"Czujnik {name} nie ma jeszcze odczytu")
        return found[-1]


# Interpreter


@dataclass
class Call:
    """Jedno wywołanie podprogramu z własnymi zmiennymi."""

    function: str
    block: int | None
    env: dict
    loops: dict = field(default_factory=dict)
    visits: dict = field(default_factory=dict)
    before: int | None = None


@dataclass(frozen=True)
class Step:
    """Ślad jednej instrukcji. env to zmienne po jej wykonaniu."""

    index: int
    function: str
    block: int
    op: str
    depth: int
    start_s: float
    frames: int
    env: dict
    note: str = ""


class FlowError(ValueError):
    def __init__(self, text, function=None, block=None):
        super().__init__(text)
        self.function, self.block = function, block


class Machine:
    """Wykonuje po jednym bloku. Cały stan jest w stack, q, ticks i index, więc można go skopiować."""

    def __init__(self, program, cfg, start, clips=None, sensors=None):
        self.program, self.cfg = program, cfg
        self.clips, self.sensors = clips or {}, sensors or Sensors()
        if errors := [p for p in check(program, cfg, self.clips) if p.level == "błąd"]:
            raise FlowError(str(errors[0]), errors[0].function, errors[0].block)
        check_pose(cfg, start)
        self.q = list(start)
        self.ticks = self.index = 0
        self.stack = [Call(MAIN, program.functions[MAIN].start, {})]
        self.types = {name: variables(f)[0] for name, f in program.functions.items()}
        self.inside = {
            (name, b.id): reachable(f, b.other, without=b.id) | {b.id}
            for name, f in program.functions.items()
            for b in f.blocks.values()
            if b.op == "Powtórz" and b.other is not None
        }

    @property
    def done(self):
        return not self.stack

    @property
    def now(self):
        """Czas programu w sekundach."""
        return self.ticks * DT

    def snapshot(self):
        return copy.deepcopy((self.stack, self.q, self.ticks, self.index))

    def restore(self, state):
        self.stack, self.q, self.ticks, self.index = copy.deepcopy(state)

    def value(self, text):
        v = parse(text)
        if v.kind == "liczba":
            return v.number
        number = self.sensors.at(v.name, self.now) if v.kind == "czujnik" else self.stack[-1].env[v.name]
        if not isfinite(number) or abs(number) > 1e6:
            raise ValueError("Liczba poza zakresem")
        return number

    def holds(self, b):
        """Wynik warunku w bieżącej chwili."""
        return RELATIONS[b.args["rel"]](self.value(b.args["left"]), self.value(b.args["right"]))

    def move(self, goal, n):
        goal = list(goal)
        if len(goal) != 6 or not all(map(isfinite, goal)) or goal != self.cfg.clamp_angles(goal):
            raise ValueError("Sprawdź zakresy osi")
        if n < 1 or n + self.ticks > MAX_FRAMES:
            raise ValueError("Limit czasu programu (10 min)")
        frames = [(list(self.q), DT)] * n if goal == self.q else list(segment(self.cfg, self.q, goal, n * DT))
        return self.emit(frames, goal)

    def emit(self, frames, goal):
        if len(frames) + self.ticks > MAX_FRAMES:
            raise ValueError("Limit czasu programu (10 min)")
        self.q = list(goal)
        self.ticks += len(frames)
        return frames

    def step(self):
        """Wykonuje bieżący blok. Zwraca ślad i klatki ruchu. Po błędzie stan pozostaje sprzed bloku."""
        if self.done:
            raise ValueError("Program już się skończył")
        saved = self.snapshot()
        call = self.stack[-1]
        name, b = call.function, self.program.functions[call.function].blocks[call.block]
        begin, depth, index = self.now, len(self.stack), self.index
        try:
            if index >= MAX_STEPS:
                raise ValueError(f"Limit {MAX_STEPS} instrukcji")
            call.visits[b.id] = call.visits.get(b.id, 0) + 1
            if call.visits[b.id] > MAX_VISITS:
                raise ValueError(f"Pętla przekroczyła {MAX_VISITS} obiegów")
            self.index += 1
            target, frames, note = self.execute(call, b)
        except (ValueError, KeyError, OverflowError) as exc:
            self.restore(saved)
            text = f"brak wartości {exc}" if isinstance(exc, KeyError) else str(exc)
            raise FlowError(f"{name}, blok {b.id} ({b.op}) • {text}", name, b.id) from exc
        call.before = b.id
        call.block = target
        # Zakończone wywołania wracają do bloku za Wywołaj, a program kończy się po głównym.
        trace = Step(index, name, b.id, b.op, depth, begin, len(frames), dict(call.env), note)
        while self.stack and self.stack[-1].block is None:
            self.stack.pop()
        return trace, frames

    def execute(self, call, b):
        a, frames, note = b.args, [], ""
        target = b.next
        if b.op == "Ustaw":
            call.env[a["name"]] = self.value(a["value"])
        elif b.op == "Dodaj":
            total = call.env[a["name"]] + self.value(a["value"])
            if abs(total) > 1e6:
                raise ValueError("Liczba poza zakresem")
            call.env[a["name"]] = total
        elif b.op == "Warunek":
            left, right = self.value(a["left"]), self.value(a["right"])
            yes = self.holds(b)
            note = f"{left:g} {a['rel']} {right:g}: {'tak' if yes else 'nie'}"
            target = b.next if yes else b.other
        elif b.op == "Powtórz":
            if b.id in call.loops and call.before in self.inside.get((call.function, b.id), ()):
                call.loops[b.id] -= 1
            else:
                count = self.value(a["count"])
                if not float(count).is_integer() or not 0 <= count <= MAX_REPEAT:
                    raise ValueError(f"Liczba powtórzeń od 0 do {MAX_REPEAT}")
                call.loops[b.id] = int(count) if b.other is not None else 0
            left = call.loops[b.id]
            note = f"zostało {left}"
            if left:
                target = b.other
                # Obiegi liczonej pętli mają własny limit, więc nie sumują się z obiegami własnych cykli.
                for key in self.inside[call.function, b.id] - {b.id}:
                    call.visits.pop(key, None)
            else:
                del call.loops[b.id]
        elif b.op == "Wywołaj":
            f = self.program.functions[a["call"]]
            env = {k: self.value(a[k]) for k in f.params}
            self.stack.append(Call(a["call"], f.start, env))
            note = ", ".join(f"{k} = {show(env[k], dim)}" for k, dim in f.params.items())
        elif b.op == "Nagranie":
            clip = self.clips[a["clip"]]
            if not clip:
                raise ValueError("Puste nagranie")
            for pose in clip:
                check_pose(self.cfg, pose)
            frames = self.move(clip[0], 15)
            frames = frames + self.emit([(list(p), DT) for p in clip[1:]], clip[-1])
        elif b.op == "Czekaj":
            frames = self.move(self.q, ceil(self.value(a["time"]) / 1000 / DT - 1e-9))
        elif b.op != "Start":
            frames = self.move(self.goal(b), 15)
        return target, frames, note

    def goal(self, b):
        a, g = b.args, self.cfg.gripper
        if b.op == "Startowa":
            return self.cfg.rest_angles
        if b.op == "Pozycja":
            return [self.value(a[f"q{i}"]) for i in range(1, 7)]
        q = list(self.q)
        if b.op == "Oś":
            q[int(a["axis"]) - 1] = self.value(a["angle"])
            return q
        gap = self.value(a["gap"]) if b.op == "Rozwarcie" else g.open_mm if b.op == "Otwórz" else g.close_mm
        if b.op == "Rozwarcie" and not g.w_min <= gap <= g.w_max:
            raise ValueError(f"Rozwarcie od {g.w_min:g} do {g.w_max:g} mm")
        q[-1] = gripper_mm_to_deg(gap, gripper_cfg=g)
        return self.cfg.clamp_angles(q)


def run(program, cfg, start, clips=None, sensors=None):
    """Cały program: klatki (kąty, czas) i ślad instrukcji."""
    machine = Machine(program, cfg, start, clips, sensors)
    frames, trace = [], []
    while not machine.done:
        step, part = machine.step()
        trace.append(step)
        frames.extend(part)
    return frames, trace


# Zamiana listy bloków


def from_rows(rows):
    """Program z listy bloków. Jednostki zmiennych wynikają z ich użycia."""
    stack, ends = [], {}
    for i, (op, _) in enumerate(rows):
        if op in ("Jeśli ≥", "Powtórz"):
            stack.append(i)
        elif op == "Koniec":
            if not stack:
                raise ValueError(f"Zbędny koniec w wierszu {i + 1}")
            ends[i] = stack.pop()
    if stack:
        raise ValueError("Brak bloku Koniec")
    closes = {start: end for end, start in ends.items()}
    split = [text.split() for _, text in rows]
    count = {"Ustaw": 2, "Dodaj": 2, "Jeśli ≥": 2, "Powtórz": 1, "Czekaj": 1, "Oś": 2, "Pozycja": 6}
    for i, (op, _) in enumerate(rows):
        if op in count and len(split[i]) != count[op]:
            raise ValueError(f"Blok {i + 1} ({op}) • sprawdź parametry")
    dims = _infer(rows, split)

    def literal(text, dim):
        if text.isidentifier() and text in dims:
            return text
        number = float(text)
        if not isfinite(number):
            raise ValueError("Liczba poza zakresem")
        return f"{int(number) if number.is_integer() else number!r}{UNIT[dim]}"

    def target(i):
        """Blok, do którego trafia program po dojściu do wiersza i."""
        while i < len(rows) and rows[i][0] == "Koniec":
            start = ends[i]
            if rows[start][0] == "Powtórz":
                return start + 2
            i += 1
        return i + 2 if i < len(rows) else None

    f = Function()
    f.blocks[1].next = target(0)
    for i, (op, text) in enumerate(rows):
        a = split[i]
        if op == "Koniec":
            continue
        b = Block(i + 2, op, next=target(i + 1))
        if op in ("Ustaw", "Dodaj"):
            b.args = dict(name=a[0], value=literal(a[1], dims[a[0]]))
        elif op == "Jeśli ≥":
            b.op, b.other = "Warunek", target(closes[i] + 1)
            b.args = dict(left=a[0], rel="≥", right=literal(a[1], dims[a[0]]))
        elif op == "Powtórz":
            b.next, b.other = target(closes[i] + 1), target(i + 1)
            b.args = dict(count=literal(a[0], NUMBER))
        elif op == "Czekaj":
            b.args = dict(time=literal(a[0], TIME))
        elif op == "Oś":
            b.args = dict(axis=a[0], angle=literal(a[1], ANGLE))
        elif op == "Pozycja":
            b.args = {f"q{k}": literal(v, ANGLE) for k, v in enumerate(a, 1)}
        elif op == "Nagranie":
            b.args = dict(clip=text)
        elif op not in OPS:
            raise ValueError(f"Nieznany blok: {op}")
        f.blocks[b.id] = b
    f.arrange()
    return from_data(to_data(Program({MAIN: f})))


def _infer(rows, split):
    """Wymiar zmiennych bez jednostek. Zmienne połączone przypisaniem mają ten sam wymiar."""
    parent = {}

    def root(name):
        parent.setdefault(name, name)
        while parent[name] != name:
            name = parent[name]
        return name

    needs = {}

    def need(text, dim):
        if text.isidentifier():
            needs.setdefault(root(text), []).append((text, dim))

    for (op, _), a in zip(rows, split):
        if op in ("Ustaw", "Dodaj", "Jeśli ≥"):
            if not a[0].isidentifier():
                raise ValueError(f"Nieprawidłowa nazwa zmiennej „{a[0]}”")
            root(a[0])
            if a[1].isidentifier() and a[1] not in ("nan", "inf", "infinity"):
                parent[root(a[1])] = root(a[0])
    for (op, _), a in zip(rows, split):
        for text in {"Oś": a[1:], "Pozycja": a}.get(op, ()):
            need(text, ANGLE)
        if op == "Czekaj":
            need(a[0], TIME)
        if op == "Powtórz":
            need(a[0], NUMBER)
    result = {}
    for name in list(parent):
        found = {d for key, items in needs.items() if root(key) == root(name) for _, d in items}
        if len(found) > 1:
            raise ValueError(f"Zmienna {name} jest używana jako {' i '.join(sorted(found))}. Rozdziel ją na dwie.")
        result[name] = found.pop() if found else NUMBER
    return result

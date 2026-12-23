"""Profile narzędzi: punkt roboczy, masa, geometria kolizyjna i zgodność z zadaniem. Wymiary w mm.

Profil opisuje wszystko, co obraca się z osią 5. Układ narzędzia ma początek na osi nadgarstka,
a oś X biegnie wzdłuż chwytaka.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

FORMAT = "robotarm-narzedzie"
LIMIT = 1_000_000
JENGA_MM = 178.85  # oś nadgarstka – środek końców szczęk
FINGER_MM = 47.0  # długość palca chwytaka adaptacyjnego
FINGER_DEG = 22.0  # zakres kąta palców w modelu
FINGER_GAP = 8.0  # rozstaw stopek przy palcach równoległych


@dataclass(frozen=True)
class ToolMass:
    """Zważone narzędzie bez ładunku. Tensor względem środka masy: xx, yy, zz, xy, xz, yz."""

    mass_g: float
    com_mm: tuple[float, float, float]
    inertia_g_mm2: tuple[float, float, float, float, float, float]


@dataclass(frozen=True)
class ToolBox:
    """Prostopadłościan w osiach narzędzia, np. wtyczka lub uchwyt czujnika."""

    name: str
    center_mm: tuple[float, float, float]
    size_mm: tuple[float, float, float]


@dataclass(frozen=True)
class ToolCalibration:
    """Wynik kreatora TCP. Kąty są zadane, bo ramię nie ma czujników położenia."""

    date: str
    points: int
    rms_mm: float
    max_mm: float
    std_mm: tuple[float, float, float]


@dataclass(frozen=True)
class ToolProfile:
    id: str
    revision: int
    name: str
    kind: str  # jenga albo adaptacyjny
    tcp: tuple[tuple[float, float, float, float], ...]
    opening_mm: tuple[float, float]
    servo_model: str
    servo_calibrated: bool
    stl: tuple[tuple[str, str], ...]  # plik i SHA-256
    boxes: tuple[ToolBox, ...] = ()
    capabilities: tuple[str, ...] = ()
    max_load_g: float | None = None
    mass: ToolMass | None = None
    calibration: ToolCalibration | None = None

    @property
    def offset(self) -> tuple[float, float, float]:
        """Położenie TCP w układzie narzędzia."""
        x, y, z = (row[3] for row in self.tcp[:3])
        return x, y, z

    @property
    def fingerprint(self) -> str:
        """Skrót danych, od których zależy ruch. Nazwa i numer wersji go nie zmieniają."""
        data = document(self)
        for key in ("format", "version", "revision", "name", "calibration"):
            del data[key]
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    @property
    def key(self) -> str:
        return f"{self.id}/{self.revision}"

    @property
    def label(self) -> str:
        return f"{self.name} • wersja {self.revision}"


def matrix(offset: tuple[float, float, float]) -> tuple[tuple[float, float, float, float], ...]:
    x, y, z = map(float, offset)
    return (1.0, 0.0, 0.0, x), (0.0, 1.0, 0.0, y), (0.0, 0.0, 1.0, z), (0.0, 0.0, 0.0, 1.0)


JENGA = ToolProfile(
    id="jenga",
    revision=1,
    name="Jenga",
    kind="jenga",
    tcp=matrix((JENGA_MM, 0, 0)),
    opening_mm=(5.0, 90.0),
    servo_model="MG90S",
    servo_calibrated=False,
    stl=(
        ("adapter_Jenga", "a53c824d3e60dc375a01fbd6007a9a842840264e3ca209e1db8b56f0da85d933"),
        ("chwytak_baza", "3e96367fdab7d2b6715bd68fcffa4873a0ea0aa77281ac8a701f2453b823e401"),
        ("gniazdo_nadgarstka", "d5bce1dbdc6c751a81056f02532254cfbc148079c11c6ea818eab5c5ddbb9169"),
        ("listwa_przednia", "7fe23d87789485cb61ec01fcdb9c8f2a94be8919717ece3220634882f42dbfb1"),
        ("listwa_tylna", "1e09166dafda4138d8ee3a1807724a59124cb98858490a7f6c3957a8fb0c97fa"),
        ("pokretlo_blokady", "9d10e6d722b4867e166fc213a97d2bcd82b28b550cbba7eed9be3f30ade0d2bd"),
        ("szczeka_przednia", "8f2e2353fb22231364bdda314510beda50f3b9ae5e6fa57a6039c4e46f26422c"),
        ("szczeka_tylna", "93c39859d061fd7beb5178cf16e43f82394aa34a219ed764f8bfbdb196bf24fb"),
        ("zebatka", "6c34538d2cb8126410ec28f7b9aeb378a6dbaa39209f5ba3e80878fbd9ced0c1"),
    ),
    capabilities=("klocek", "stanowisko"),
)
# Osobny profil. TCP leży między stopkami przy palcach równoległych do osi chwytaka.
ADAPTIVE = ToolProfile(
    id="adaptacyjny",
    revision=2,
    name="Adaptacyjny",
    kind="adaptacyjny",
    tcp=matrix((157.65, 0, -20.4)),
    opening_mm=(FINGER_GAP, 43.2),
    servo_model="MG90S",
    servo_calibrated=False,
    stl=(
        ("gniazdo_nadgarstka", "d5bce1dbdc6c751a81056f02532254cfbc148079c11c6ea818eab5c5ddbb9169"),
        ("korpus_adaptacyjny", "2573f5668232c60057482c867e15a3af781efcad6837c617a67775a5e71a4091"),
        ("palec_bierny", "09dfe282b7864726582cfc61cab7a00a43975cec68828f286175285e90fbc3a6"),
        ("palec_napedowy", "083d9c2640380a7f32a6d9985ec40b536b67a33822d113dc5bc4510051b0c2ed"),
        ("pokretlo_blokady", "9d10e6d722b4867e166fc213a97d2bcd82b28b550cbba7eed9be3f30ade0d2bd"),
        ("stopka_A", "9cb72495942c73bec0b307b8e74593cbc339fe6fd1ea9be16d8282fc92173b5a"),
        ("stopka_B", "648da11caf013edcee6612810b756a1c62aab2d7c44953cf390b712e5981d8a2"),
    ),
)
BUILTIN = {tool.id: tool for tool in (JENGA, ADAPTIVE)}


def _vector(n: int) -> dict[str, Any]:
    return dict(type="array", items=dict(type="number"), minItems=n, maxItems=n)


def _object(optional: tuple[str, ...] = (), **fields: Any) -> dict[str, Any]:
    required = [key for key in fields if key not in optional]
    return dict(type="object", properties=fields, required=required, additionalProperties=False)


_POSITIVE = dict(type="number", exclusiveMinimum=0)
_COUNT = dict(type="integer", minimum=1)
_ERROR = dict(type="number", minimum=0)
_LABEL = dict(type="string", minLength=1, maxLength=80)
_NAME = dict(type="string", pattern="^[A-Za-z0-9_-]{1,40}$")
SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Profil narzędzia Robot Arm",
    **_object(
        format=dict(const=FORMAT),
        version=dict(const=1),
        id=_NAME,
        revision=_COUNT,
        name=_LABEL,
        kind=dict(enum=["jenga", "adaptacyjny"]),
        tcp=dict(type="array", items=_vector(4), minItems=4, maxItems=4),
        opening_mm=_vector(2),
        servo_model=_LABEL,
        servo_calibrated=dict(type="boolean"),
        stl=dict(
            type="object", minProperties=1, additionalProperties=dict(type="string", pattern="^[0-9a-f]{64}$")
        ),
        boxes=dict(
            type="array",
            maxItems=20,
            items=_object(name=_NAME, center_mm=_vector(3), size_mm=dict(_vector(3), items=_POSITIVE)),
        ),
        capabilities=dict(type="array", items=dict(enum=["klocek", "stanowisko"]), uniqueItems=True),
        max_load_g=dict(anyOf=[dict(type="null"), _POSITIVE]),
        mass=dict(
            anyOf=[
                dict(type="null"),
                _object(mass_g=_POSITIVE, com_mm=_vector(3), inertia_g_mm2=_vector(6)),
            ]
        ),
        calibration=dict(
            anyOf=[
                dict(type="null"),
                _object(
                    date=dict(type="string", pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
                    points=_COUNT,
                    rms_mm=_ERROR,
                    max_mm=_ERROR,
                    std_mm=dict(_vector(3), items=_ERROR),
                ),
            ]
        ),
    ),
}


def _typed(value: Any, kind: str) -> bool:
    if kind in ("number", "integer"):
        number = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        return number and (kind == "number" or value == int(value))
    python = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
    return isinstance(value, python[kind])


def violation(value: Any, schema: Mapping[str, Any], path: str = "profil") -> str | None:
    """Pierwsza niezgodność z SCHEMA albo None. Obsługuje tylko użyte w nim słowa kluczowe."""
    if "anyOf" in schema:
        found = [violation(value, option, path) for option in schema["anyOf"]]
        return None if None in found else found[-1]
    if "const" in schema and value != schema["const"]:
        return f"{path}: wymagane {schema['const']}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{path}: dozwolone {', '.join(schema['enum'])}"
    if "type" in schema and not _typed(value, schema["type"]):
        return f"{path}: wymagany typ {schema['type']}"
    if isinstance(value, dict):
        fields = schema.get("properties", {})
        if missing := [key for key in schema.get("required", ()) if key not in value]:
            return f"{path}: brak pola {missing[0]}"
        if len(value) < schema.get("minProperties", 0):
            return f"{path}: puste pole"
        for key, item in value.items():
            rule = fields.get(key, schema.get("additionalProperties", {}))
            if rule is False:
                return f"{path}: nieznane pole {key}"
            if found_error := violation(item, rule, f"{path}.{key}"):
                return found_error
    elif isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", math.inf):
            return f"{path}: błędna liczba elementów"
        if schema.get("uniqueItems") and len(set(map(str, value))) != len(value):
            return f"{path}: powtórzony element"
        for i, item in enumerate(value):
            if found_error := violation(item, schema.get("items", {}), f"{path}[{i}]"):
                return found_error
    elif isinstance(value, str):
        if not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", math.inf):
            return f"{path}: błędna długość tekstu"
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            return f"{path}: niedozwolona wartość"
    elif isinstance(value, (int, float)):
        if value < schema.get("minimum", -math.inf) or value <= schema.get("exclusiveMinimum", -math.inf):
            return f"{path}: wartość poza zakresem"
    return None


def document(tool: ToolProfile) -> dict[str, Any]:
    """Zawartość pliku JSON."""
    data = json.loads(json.dumps(asdict(tool)))
    data["stl"] = dict(tool.stl)
    return dict(format=FORMAT, version=1, **data)


def parse(data: Any) -> ToolProfile:
    """Sprawdza dane i tworzy profil. Błędne dane zgłaszają ValueError."""
    if error := violation(data, SCHEMA):
        raise ValueError(error)
    rows = data["tcp"]
    turn = [[abs(rows[i][j] - (i == j)) for j in range(3)] for i in range(3)]
    if max(map(max, turn)) > 1e-9 or list(rows[3]) != [0, 0, 0, 1]:
        raise ValueError("profil.tcp: obsługiwane jest przesunięcie TCP bez obrotu")
    offset = tuple(float(row[3]) for row in rows[:3])
    if not 80 <= offset[0] <= 400 or max(map(abs, offset[1:])) > 80:
        raise ValueError("profil.tcp: X 80–400 mm, Y i Z do ±80 mm")
    low, high = data["opening_mm"]
    if not 0 <= low < high:
        raise ValueError("profil.opening_mm: wymagane 0 ≤ minimum < maksimum")
    boxes = tuple(ToolBox(b["name"], tuple(b["center_mm"]), tuple(b["size_mm"])) for b in data["boxes"])
    if len({b.name for b in boxes}) != len(boxes):
        raise ValueError("profil.boxes: powtórzona nazwa")
    mass = data["mass"] and ToolMass(
        data["mass"]["mass_g"], tuple(data["mass"]["com_mm"]), tuple(data["mass"]["inertia_g_mm2"])
    )
    if mass:
        xx, yy, zz, xy, xz, yz = mass.inertia_g_mm2
        minors = xx, xx * yy - xy * xy, xx * (yy * zz - yz * yz) - xy * (xy * zz - yz * xz) + xz * (xy * yz - yy * xz)
        if min(minors) <= 0 or 2 * max(xx, yy, zz) > (xx + yy + zz) * (1 + 1e-9):
            raise ValueError("profil.mass: tensor bezwładności nie opisuje rzeczywistej bryły")
    reference = BUILTIN[data["kind"]]
    if set(data["stl"]) != set(dict(reference.stl)):
        raise ValueError(f"profil.stl: wymagane pliki narzędzia {reference.name}")
    calibration = data["calibration"]
    if calibration:
        calibration = ToolCalibration(**{**calibration, "std_mm": tuple(calibration["std_mm"])})
    return ToolProfile(
        data["id"], int(data["revision"]), data["name"], data["kind"], matrix(offset), (float(low), float(high)),
        data["servo_model"], data["servo_calibrated"], tuple(sorted(data["stl"].items())), boxes,
        tuple(data["capabilities"]), data["max_load_g"], mass or None, calibration or None,
    )  # fmt: skip


def loads(text: str) -> ToolProfile:
    try:
        return parse(json.loads(text))
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Plik profilu nie jest poprawnym JSON") from exc


def read(path: Path) -> ToolProfile:
    if Path(path).stat().st_size > LIMIT:
        raise ValueError("Profil przekracza 1 MB")
    return loads(Path(path).read_text(encoding="utf-8-sig"))


def dumps(tool: ToolProfile) -> str:
    return json.dumps(document(tool), ensure_ascii=False, indent=2) + "\n"


@dataclass(frozen=True)
class Task:
    name: str
    capability: str | None = None
    opening_mm: float = 0.0
    load_g: float = 0.0


TASKS = {
    "ruch": Task("Ruch bez ładunku"),
    "klocek": Task("Przenoszenie klocka Jenga", "klocek", 37, 18),
    "sortowanie": Task("Sortowanie i układanie", "klocek", 37, 18),
    "wieża": Task("Wieża z podajnika", "klocek", 87, 18),
    "stanowisko": Task("Stanowisko serwisowe", "stanowisko"),
}
MISSING = {
    "klocek": "chwytanie klocka Jenga nie jest potwierdzone",
    "stanowisko": "brak limitów serwa chwytaka dla tego narzędzia",
}


def conflicts(tool: ToolProfile, task: str) -> list[str]:
    """Powody, dla których narzędzie nie wykona zadania."""
    need = TASKS[task]
    found = []
    if need.capability and need.capability not in tool.capabilities:
        found.append(MISSING[need.capability])
    if need.opening_mm > tool.opening_mm[1]:
        found.append(f"rozwarcie {tool.opening_mm[1]:g} mm, potrzebne {need.opening_mm:g} mm")
    if tool.max_load_g is not None and need.load_g > tool.max_load_g:
        found.append(f"dopuszczalny ładunek {tool.max_load_g:g} g, klocek waży {need.load_g:g} g")
    return found


def require(tool: ToolProfile, task: str) -> None:
    if found := conflicts(tool, task):
        raise ValueError(f"{TASKS[task].name} • narzędzie {tool.name}: {'; '.join(found)}")

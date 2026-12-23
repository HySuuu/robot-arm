"""Wspólny wynik planowania ruchu, mapy, sortowania i wieży."""

from dataclasses import dataclass, field
from enum import Enum
from time import perf_counter
from typing import Any

from .codes import Code
from .faults import Message, message


class PlanKind(Enum):
    MOTION = "ruch"
    MAP = "mapa"
    SORT = "sortowanie"
    TOWER = "wieża"


class PlanStatus(Enum):
    COMPLETE = "pełny"
    PARTIAL = "częściowy"
    CANCELLED = "anulowany"
    FAILED = "błąd"


def progress(completed: int, count: int) -> PlanStatus:
    return PlanStatus.COMPLETE if completed == count else PlanStatus.PARTIAL


@dataclass(frozen=True)
class PlanResult:
    """data trzyma ruch do odtworzenia, report szczegóły do zapisu w JSON."""

    kind: PlanKind
    status: PlanStatus
    data: Any = None
    count: int = 0
    completed: int = 0
    report: dict = field(default_factory=dict)
    reordered: bool = False  # sortowanie w odwrotnej kolejności po pierwszej nieudanej próbie
    error: Message | None = None
    seconds: float = 0.0  # czas obliczeń

    @property
    def ok(self) -> bool:
        return self.status in (PlanStatus.COMPLETE, PlanStatus.PARTIAL)

    @property
    def missing(self) -> int:
        return self.count - self.completed

    def summary(self) -> dict:
        """Te same pola dla każdego rodzaju planu."""
        return dict(
            kind=self.kind.value,
            status=self.status.value,
            count=self.count,
            completed=self.completed,
            missing=self.missing,
            seconds=round(self.seconds, 3),
            error=self.error and self.error.code.name,
        )


def tower(trials: list, report: dict) -> PlanResult:
    count, completed = report["count"], report["completed"]
    return PlanResult(PlanKind.TOWER, progress(completed, count), trials, count, completed, report)


def sorting(batches: list, reordered: bool) -> PlanResult:
    n = len(batches)
    return PlanResult(PlanKind.SORT, PlanStatus.COMPLETE, batches, n, n, reordered=reordered)


def motion(kind: str, data: Any) -> PlanResult:
    """Trasa ma jeden cel. Mapa liczy próbki, a kolizja próbki to dane, nie brak wyniku."""
    if kind == "map":
        return PlanResult(PlanKind.MAP, PlanStatus.COMPLETE, data, len(data), len(data))
    return PlanResult(PlanKind.MOTION, PlanStatus.COMPLETE, data, 1, 1)


def failed(kind: PlanKind, exc: BaseException) -> PlanResult:
    stopped = isinstance(exc, InterruptedError)
    return PlanResult(
        kind,
        PlanStatus.CANCELLED if stopped else PlanStatus.FAILED,
        error=message(Code.PLAN_CANCELLED if stopped else exc),
    )


def timed(kind: PlanKind, plan) -> PlanResult:
    """Uruchamia plan() i zamienia wyjątek na wynik z błędem."""
    from dataclasses import replace

    start = perf_counter()
    try:
        result = plan()
    except Exception as exc:  # noqa: BLE001 - błąd pokazuje okno
        result = failed(kind, exc)
    return replace(result, seconds=perf_counter() - start)

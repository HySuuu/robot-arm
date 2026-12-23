"""Decyzja o wznowieniu wieży. Okno tylko pokazuje propozycję i przekazuje odpowiedź."""

from dataclasses import dataclass

import numpy as np

from host.config import BLOCK, BlockConfig

from .alignment import consistent
from .codes import Code
from .faults import Fault
from .measurement import Measurement, Source
from .resume import inspect_tower
from .scene_diff import compare


class SceneChanged(Fault):
    def __init__(self, diff):
        super().__init__(Code.SCENE_CHANGED, diff=diff)
        self.diff = diff


@dataclass(frozen=True, eq=False)
class Proposal:
    """Stan wieży do potwierdzenia przez użytkownika."""

    fields: str
    tracks: list
    mat: np.ndarray | None
    loose: list
    initial: list
    model: dict
    measurement: Measurement | None  # pomiar użyty jako podstawa
    size: BlockConfig = BLOCK

    @property
    def visible(self):
        return [row["field"] for row in self.initial if row["visible_id"] is not None]

    @property
    def manual(self):
        return [row["field"] for row in self.initial if row["visible_id"] is None]


def reference(model, measurement):
    """Podpowiedź z pomiaru dostaje jego źródło zamiast oznaczenia wpisu ręcznego."""
    if model["reference_source"] == Source.MANUAL.label and measurement:
        model["reference_source"] = measurement.origin.source.label
        return True
    return False


def propose(tracks, fields, camera, mat=None, measurement=None, **options):
    tracks = list(tracks)
    loose, initial, model = inspect_tower(tracks, fields, camera, **options)
    used = measurement if measurement and measurement.anchor and fields.endswith(measurement.anchor) else None
    reference(model, used)
    return Proposal(fields, tracks, mat, loose, initial, model, used, options.get("size", BLOCK))


def check_scene(proposal, tracks, mat):
    """Scena z chwili pytania musi odpowiadać scenie z chwili odpowiedzi."""
    diff = compare(proposal.tracks, tracks, proposal.mat, mat)
    if not diff.same:
        raise SceneChanged(diff)


def check_fields(proposal, tracks, camera):
    _, current, model = inspect_tower(tracks, proposal.fields, camera, size=proposal.size)
    if current != proposal.initial or not consistent(proposal.model, model):
        raise Fault(Code.FIELDS_CHANGED)


def still_valid(result, tracks, fields, camera, renumbered=None, size=BLOCK):
    """Czy gotowy plan opisuje nadal te same pola. Śledzenie mogło zmienić numery klocków."""
    _, current, model = inspect_tower(tracks, fields, camera, size=size)
    numbers = {after: before for before, after in (renumbered or {}).items()}
    current = [{**row, "visible_id": numbers.get(row["visible_id"], row["visible_id"])} for row in current]
    return current == result["initial"] and consistent(result["alignment"], model)

"""Reconcile visible faces with a proposed nominal tower before offline planning."""

from host.config import BLOCK
from host.simulation.assembly import overlap
from host.simulation.tower import slot

from .alignment import estimate, reference
from .codes import Code
from .evidence import reproject
from .faults import Fault
from .watch import angle_delta, distance


def reconcile(tracks, declaration, camera=None, **options):
    return inspect_tower(tracks, declaration, camera, **options)[:2]


def inspect_tower(tracks, declaration, camera=None, *, measure=False, size=BLOCK, layers=None):
    """Zajęte pola, luźne klocki i położenie wieży. layers to limit warstw z layer_limit albo None."""
    most = None if layers is None else 3 * layers
    declaration, base = reference(declaration)
    if len(dict(tracks)) != len(tracks):
        raise Fault(Code.FIELDS_REPEATED_ID)
    automatic = declaration.strip().lower() == "auto"
    try:
        labels = [] if automatic else [int(v) for v in declaration.replace(",", " ").split()]
    except ValueError:
        raise Fault(Code.FIELDS_FORMAT) from None
    if not automatic and (
        not labels or len(set(labels)) != len(labels) or min(labels) < 1 or (most and max(labels) > most)
    ):
        raise Fault(Code.FIELDS_RANGE, last=f" do {most}" if most else "")
    fixed = {n - 1 for n in labels}
    layer = max(fixed, default=0) // 3
    if not set(range(layer * 3)) <= fixed:
        raise Fault(Code.FIELDS_LOWER)
    if layer and (camera is None or camera[2] <= size.height_mm * (layer + 1)):
        raise Fault(Code.FIELDS_CAMERA)
    seen = {}
    loose = []
    for key, obj in tracks:
        if obj.kind != "Klocek Jenga" or obj.z != 0:
            raise Fault(Code.FIELDS_JENGA)
        face = reproject(obj, camera, size.height_mm * (layer + 1))
        matches = [
            i
            for i in range(3 * layer, 3 * layer + 3)
            if distance(face, slot(i, size)) <= 10 and angle_delta(face, slot(i, size)) <= 5
        ]
        if matches:
            i = matches[0]
            if i in seen or (not automatic and i not in fixed):
                raise Fault(Code.FIELDS_CONFLICT, field=i + 1)
            fixed.add(i)
            seen[i] = key
        elif any(overlap(item.box, slot(j, size).obstacle().box) for item in (obj, face) for j in range(3)):
            raise Fault(Code.FIELDS_NEAR, key=key)
        else:
            loose.append((key, obj))
    if not fixed:
        raise Fault(Code.FIELDS_NONE)
    if len(fixed) == most:
        raise Fault(Code.FIELDS_COMPLETE)
    if (not loose and not measure) or (most and len(loose) + len(fixed) > most):
        raise Fault(Code.FIELDS_COUNT, limit=f" to {most}" if most else " ustala zasięg ramienia")
    initial = [dict(field=i + 1, visible_id=seen.get(i)) for i in sorted(fixed)]
    return loose, initial, estimate(tracks, initial, camera, base, size)

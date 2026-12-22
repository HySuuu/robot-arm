from dataclasses import replace

import pytest

from host.simulation.tower import slot

from .resume import reconcile
from .test_scattered import scene


def test_auto():
    loose = scene()[:1]
    obj = slot(1).obstacle()
    assert reconcile(loose + [(10, replace(obj, yaw=obj.yaw + 180))], "auto") == (
        loose,
        [dict(field=2, visible_id=10)],
    )
    with pytest.raises(ValueError, match="obrót"):
        reconcile(loose + [(10, replace(obj, yaw=obj.yaw + 6))], "auto")


@pytest.mark.parametrize("text", ["auto", "0", "2 2", "1 4", "10", "1 2 3 5", "", "x"])
def test_invalid(text):
    with pytest.raises(ValueError):
        reconcile(scene()[:1], text)


def test_upper():
    obj = slot(4).obstacle()
    face = replace(obj, x=obj.x * 785 / 770, y=obj.y * 785 / 770, z=0)
    tracks = scene()[:1] + [(10, face)]
    with pytest.raises(ValueError, match="pomiar podstawy"):
        reconcile(tracks, "1,2,3,5", (0, 0, 800))
    _, initial = reconcile(tracks, "1,2,3,5 @ 0 0", (0, 0, 800))
    assert [i["visible_id"] for i in initial] == [None, None, None, 10]
    with pytest.raises(ValueError, match="Konflikt"):
        reconcile(tracks, "1 2 3 4", (0, 0, 800))

import json

import pytest

from studio3.release import INDEX, verify
from tools.studio3_package import assemble


def test_portable_package(tmp_path):
    count = assemble(tmp_path, True)
    assert "--festival" in (tmp_path / "POKAZ.cmd").read_text()
    assert "--cpu" in (tmp_path / "TRYB-CPU.cmd").read_text()
    assert "--verify" in (tmp_path / "SPRAWDZ.cmd").read_text()
    (tmp_path / "extra.robotarm").write_bytes(b"data")
    assert count == verify(tmp_path)
    (tmp_path / "hardware/production/RA-P02-A.pdf").unlink()
    (tmp_path / "START.txt").write_bytes(b"X")
    with pytest.raises(ValueError) as err:
        verify(tmp_path)
    assert "Brak" in str(err.value) and "Zmieniono" in str(err.value)


@pytest.mark.parametrize("bad", [{}, {"version": "old", "files": {}}, None])
def test_bad_index(tmp_path, bad):
    (tmp_path / INDEX).write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        verify(tmp_path)


def test_outside_root(tmp_path):
    assemble(tmp_path, False)
    p = tmp_path / INDEX
    data = json.loads(p.read_text())
    data["files"] = {"../other": "x"}
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="ścieżka"):
        verify(tmp_path)

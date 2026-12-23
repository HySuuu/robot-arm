import pytest

from host.config import load_config
from tests.firmware_port import FirmwarePort, build
from tools.check_reset import Probe, main, run


class Board:
    """Uno z zegarem próby. Reset następuje po otwarciu portu lub impulsie DTR."""

    def __init__(self, uno, on_open=True):
        self.uno, self.on_open = uno, on_open
        self.now = 0.0
        self.boot = None
        self._dtr = True

    def __call__(self):
        if self.on_open:
            self.boot = self.now + 2.4
        return self

    def sleep(self, seconds):
        self.now += seconds
        if self.boot is not None and self.now >= self.boot:
            self.boot = None
            self.uno.reset()
        self.uno.wait(10) if round(self.now * 200) % 2 else None

    dtr = property(lambda self: self._dtr)

    @dtr.setter
    def dtr(self, value):
        if value and not self._dtr:
            self.boot = self.now + 2.4
        self._dtr = value

    in_waiting = property(lambda self: self.uno.in_waiting)

    def read(self, n):
        return self.uno.read(n)

    def write(self, data):
        return self.uno.write(data)

    def close(self):
        self.uno.rx = b""


@pytest.fixture
def uno(tmp_path):
    port = FirmwarePort(build(tmp_path))
    port.rx = b""
    yield port
    port.stop()


def test_reset_probe_never_arms(uno):
    board = Board(uno)
    results = run(Probe(board, lambda: board.now, board.sleep), load_config())
    assert len(results) == 12 and all(r["zgodne"] is not False for r in results)
    assert results[0]["wynik"] == pytest.approx(2.4, abs=0.05)
    assert not any(f.strip("<>").split(":")[-1][0] in "RAJH" for f in uno.tx)
    assert all(row == uno.track[0] for row in uno.track)


def test_board_without_auto_reset(uno):
    board = Board(uno, on_open=False)
    results = run(Probe(board, lambda: board.now, board.sleep), load_config(), timeout=1)
    assert results == [dict(proba="otwarcie portu: czas do READY w s", wynik=None, zgodne=False)]
    assert not uno.tx


@pytest.mark.parametrize("frame", ["<R>", "<H>", "<A>", "<J0+>", "<@5A0001:R>"])
def test_motion_frames_are_refused(frame):
    with pytest.raises(ValueError):
        Probe(None).send(frame)


def test_confirmation_is_required(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["--port", "COM3", "--out", str(tmp_path / "wynik.json")])
    assert "Odłącz zasilanie serw" in capsys.readouterr().err

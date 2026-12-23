"""Zgoda na ruch i jedyna droga ramek z kamery do sterownika.

Podgląd liczy kąty zawsze. Do ramienia trafiają dopiero przez Control.send, a ruch zaczyna
wyłącznie jawne wznowienie przez operatora.
"""

from __future__ import annotations

from enum import Enum
import time

from host.serial_link import SerialLink
from host.serial_link.serial_control import _toggle_stop


class Channel(Enum):
    PREVIEW = "podgląd"  # bez portu, nie ma czego wysłać
    DRY = "ramki na ekranie"
    DRIVE = "sterowanie"


class Control:
    """Stan STOP jednej sesji kamery. Każde zdarzenie może zatrzymać, a tylko toggle() i resume() wznawiają."""

    def __init__(self, link: SerialLink | None, *, dry_run: bool, echo=print) -> None:
        self.link = link
        self.channel = Channel.DRIVE if link is not None else Channel.DRY if dry_run else Channel.PREVIEW
        self.echo = echo
        self.sent: list[float] | None = None  # kąty ostatniej wysłanej ramki
        self.stopped = bool(link and link.stopped)

    @property
    def dry_run(self) -> bool:
        return self.channel is Channel.DRY

    def hold(self) -> None:
        """Zatrzymuje obliczanie poleceń. Sam nie wysyła STOP, bo zrobił to już sterownik albo wywołujący."""
        self.stopped = True

    def stop(self) -> None:
        self.stopped = True
        if self.link is not None:
            self.link.send_stop()

    def follow(self) -> None:
        """Przejmuje blokadę zgłoszoną przez połączenie, np. po resecie Uno."""
        if self.link is not None and self.link.interlock is True:
            self.stopped = True

    def toggle(self) -> None:
        self.stopped = _toggle_stop(self.link, self.stopped, dry_run=self.dry_run)

    def resume(self) -> None:
        if self.stopped:
            self.toggle()

    def change(self, apply) -> bool:
        """Zmiana operatora lub profilu tylko przy STOP. Po niej STOP nadal obowiązuje."""
        if not self.stopped:
            return False
        apply()
        return True

    def send(self, packet: str, angles=None) -> bool:
        """Wysyła ramkę tylko w trybie sterowania, bez STOP i z połączeniem."""
        if self.stopped or self.channel is Channel.PREVIEW:
            return False
        if self.channel is Channel.DRY:
            self.echo(packet)
            return True
        if self.link is None or not self.link.connected or self.link.stopped:
            return False
        if not self.link.send_frame(packet):
            return False
        self.sent = angles
        return True

    def pose(self) -> list[float] | None:
        """Pozycja ramienia przed wznowieniem: świeży status Uno, a bez niego ostatnia wysłana ramka."""
        status = self.link.last_status if self.link is not None else None
        if status is not None and time.monotonic() - status.timestamp < 1:
            return list(map(float, status.angles))
        return self.sent

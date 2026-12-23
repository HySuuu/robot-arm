"""Komunikaty i błędy z kodem. Tekst powstaje dopiero przy wyświetlaniu."""

from dataclasses import dataclass, field

from .codes import Code
from .messages import text


@dataclass(frozen=True)
class Message:
    code: Code
    data: dict = field(default_factory=dict)

    def __str__(self):
        return text(self)


class Fault(ValueError):
    """Błąd z kodem. Tekst powstaje dopiero przy wyświetlaniu."""

    def __init__(self, code, **data):
        super().__init__(code)
        self.code = code
        self.data = data

    @property
    def message(self):
        return Message(self.code, self.data)

    def __str__(self):
        return str(self.message)


def message(value):
    """Zamienia błąd, kod lub tekst starszego modułu na komunikat."""
    if isinstance(value, Message):
        return value
    if isinstance(value, Fault):
        return value.message
    if isinstance(value, Code):
        return Message(value)
    return Message(Code.DETAIL, dict(text=str(value)))

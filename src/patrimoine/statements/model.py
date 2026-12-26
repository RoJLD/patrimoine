"""What a statement holds, whatever file it came from."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field


class Unreadable(ValueError):
    """A file that is not read: ``code`` says why, ``columns`` the titles seen (never a figure)."""

    def __init__(self, code: str, columns: list[str] | None = None):
        super().__init__(f"the file is not read: {code}")
        self.code = code
        self.columns = columns or []


@dataclass
class Row:
    """One line held: a share, or a cash balance (``cash``). ``None`` is what the file does not say."""

    quantity: float | None
    name: str = ""
    isin: str | None = None
    ticker: str | None = None
    price: float | None = None
    currency: str | None = None
    price_date: dt.date | None = None
    unit_cost: float | None = None
    cost: float | None = None        # the whole line's
    amount: float | None = None      # the whole line's value, as the file gives it
    cash: bool = False
    kind: str | None = None          # the asset class, when the file says it
    notes: list[str] = field(default_factory=list)


@dataclass
class Statement:
    """One account of the file. ``kind``: ``balance`` (its cash alone) or ``positions`` (all it holds)."""

    format: str
    kind: str
    date: dt.date | None = None
    currency: str | None = None
    hint: str = ""                   # the last four characters of its number, to tell two accounts apart
    rows: list[Row] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: list[int] = field(default_factory=list)   # the file's rows that could not be read, by their number

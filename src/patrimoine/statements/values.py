"""The numbers and the dates of a file, as French and English exports write them."""

from __future__ import annotations

import datetime as dt
import math
import re
import unicodedata
from collections.abc import Iterable

SPACES = re.compile(r"[\s\u00a0\u202f'’]")
SIGNS = {"€": "EUR", "$": "USD", "£": "GBP"}
NUMBER = re.compile(r"^[+-]?(\d[\d.,]*|[.,]\d+)$")
CODE = re.compile(r"\b([A-Z]{3})\b")
DAY = re.compile(r"(?<!\d)(\d{1,4})([/.-])(\d{1,2})\2(\d{2,4})(?!\d)")


def plain(text: str) -> str:
    """A title without its accents, its case and its signs: ``Quantité (titres)`` is ``quantite titres``."""
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(text))
    ascii_only = unicodedata.normalize("NFKD", split).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_only))


def currency_of(cell: str) -> str | None:
    """The currency a cell names beside its amount (``12,50 €``, ``USD 12.50``), if any."""
    for sign, code in SIGNS.items():
        if sign in cell:
            return code
    found = CODE.search(cell)
    return found[1] if found else None


def _bare(cell: str) -> str:
    """The cell's digits, signs and separators; ``(12,50)`` and ``12,50-`` are negative."""
    text = SPACES.sub("", str(cell)).replace("−", "-").replace("%", "")
    text = re.sub(r"[€$£]|(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])|(?i:euros?)", "", text)
    if text.startswith("(") and text.endswith(")"):
        return "-" + text[1:-1]
    return "-" + text[:-1] if text.endswith("-") else text


def decimal_of(cells: Iterable[str]) -> str | None:
    """The decimal separator the cells of one column prove, ``None`` when none does (``1,234`` alone says nothing)."""
    for cell in cells:
        text = _bare(cell)
        if not NUMBER.match(text):
            continue
        comma, dot = text.rfind(","), text.rfind(".")
        if comma >= 0 and dot >= 0:
            return "," if comma > dot else "."
        at = max(comma, dot)
        if at < 0:
            continue
        sign = text[at]
        if text.count(sign) > 1:
            return "." if sign == "," else ","
        if len(text) - at - 1 != 3 or text.lstrip("+-")[: at].lstrip("0") in ("", sign):
            return sign
    return None


def number(cell: str | None, decimal: str) -> float | None:
    """The cell's number, ``None`` when it holds none."""
    text = _bare(cell or "")
    if not NUMBER.match(text):
        return None
    text = text.replace("." if decimal == "," else ",", "").replace(decimal, ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def month_first(cells: Iterable[str]) -> bool:
    """Whether a column's dates are written the American way: only when one proves it (``12/31/2026``)."""
    found = [m for m in (DAY.search(str(c)) for c in cells) if m and len(m[1]) <= 2]
    return any(int(m[3]) > 12 for m in found) and not any(int(m[1]) > 12 for m in found)


def day_of(cell: str, american: bool = False) -> dt.date | None:
    """The first date the cell holds: ``2026-12-31``, ``31/12/2026``, ``31.12.26``, a time after it or not."""
    found = DAY.search(str(cell))
    if not found:
        return None
    a, b, c = found[1], int(found[3]), found[4]
    if len(a) == 4:
        year, month, day = int(a), b, int(c)
    else:
        year = int(c) + (2000 if len(c) == 2 else 0)
        day, month = (b, int(a)) if american else (int(a), b)
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None

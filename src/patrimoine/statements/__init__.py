"""What a bank's or a broker's own file says of an account (wi-patrimoine-imports): its balance, or the shares held.

``read`` takes the file's bytes and gives its ``Statement``s, one per account and currency. It reads no network, keeps
nothing and knows no institution: an OFX file by its tags, a CSV file by its column titles. What it cannot tell is
left empty or noted, never made up; ``Unreadable`` says why a file is refused, without quoting its figures.
"""

from __future__ import annotations

import codecs

from .model import Row, Statement, Unreadable
from .ofx import is_ofx, read_ofx
from .table import read_csv

__all__ = ["Row", "Statement", "Unreadable", "decode", "read"]


def decode(content: bytes) -> str:
    """The file's text: its byte order mark, else UTF-8, else Windows' own encoding, which older bank exports use."""
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return content.decode("utf-16", errors="replace")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def read(content: bytes) -> list[Statement]:
    """The accounts of the file, each with its lines, or ``Unreadable``."""
    if not content.strip():
        raise Unreadable("empty")
    if content.startswith(b"%PDF"):
        raise Unreadable("pdf")
    if content.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        raise Unreadable("spreadsheet")
    text = decode(content)
    return read_ofx(text) if is_ofx(text) else read_csv(text)

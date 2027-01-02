"""The persisted formats' version rule (docs/formats.md): tolerant readers, strict writers.

A file of a higher ``v`` than this code knows is refused, never overwritten; a file without ``v`` reads as
version 1.
"""

from __future__ import annotations

from typing import Any

KNOWN = {"snapshot": 1, "loans": 1, "income": 1, "goals": 1, "personal": 1, "crypto-sales": 1, "collect": 1, "defi": 1}


class FormatTooNew(ValueError):
    """A file written by a newer Patrimoine: refused, never read as if it were older nor overwritten."""


def check_version(raw: Any, fmt: str, where: str = "") -> dict:
    """``raw`` as a mapping whose ``v`` this code reads; ``FormatTooNew`` when it is newer."""
    data = raw if isinstance(raw, dict) else {}
    v = int(data.get("v", 1))
    if v > KNOWN[fmt]:
        raise FormatTooNew(f"{where or fmt}: format {fmt} v{v} is newer than this Patrimoine reads (v{KNOWN[fmt]})")
    return data

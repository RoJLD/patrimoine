"""What is saved each month, as the owner's budget app says it (wi-patrimoine-budget-savings).

The budget app writes ``budget/shared/personal/budget/mois.json`` in the folder the owner's apps share, the hub kit's
feed format 1: one record per month and compartment, in euros, transfers between the owner's own accounts left out
(docs/formats.md). The personal compartment alone is read here: a business's money is not the household's savings. The
file is read only while the owner allows it (``links``, asked before each reading), copied nowhere, and never added to
``income.yaml``. Without it nothing changes.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from .links import linked_root

TOPIC = "budget/mois"
FILE = Path("budget") / "shared" / "personal" / f"{TOPIC}.json"
VERSION = 1
MAX_BYTES = 4 * 1024 * 1024
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
AVERAGED = 6   # how many of the last complete months the averages hold
AMOUNTS = ("income", "expenses", "net")


def _amount(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _usable(r: object) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("month"), str) and bool(MONTH.match(r["month"]))
            and isinstance(r.get("compartment"), str) and r.get("currency") == "EUR" and isinstance(r.get("complete"), bool)
            and all(_amount(r.get(k)) for k in AMOUNTS))


def _records(path: Path) -> tuple[list[dict], str | None]:
    """The records, or why the file cannot be used. One unusable record refuses it all: an average short of a month
    would pass for a true one."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8")) if path.stat().st_size <= MAX_BYTES else None
    except (OSError, ValueError, RecursionError):
        return [], "invalid"
    v = raw.get("v") if isinstance(raw, dict) else None
    if type(v) is int and v > VERSION:
        return [], "newer-format"
    records = raw.get("records") if v == VERSION and raw.get("topic") == TOPIC and raw.get("owner") == "budget" else None
    if not isinstance(records, list) or not all(map(_usable, records)):
        return [], "invalid"
    own = [r for r in records if r["compartment"] == "perso"]
    return ([], "invalid") if len({r["month"] for r in own}) < len(own) else (own, None)


def savings() -> dict | None:
    """The personal months, newest first, and the averages of the last complete ones; None when the budget app is not
    there or the owner did not allow it. ``problem`` says why its file is not used."""
    root = linked_root("budget", "patrimoine", TOPIC)
    if root is None or not (root / FILE).exists():
        return None
    records, problem = _records(root / FILE)
    months = sorted(({k: r[k] for k in ("month", *AMOUNTS, "complete")} for r in records), key=lambda r: r["month"], reverse=True)
    last = [m for m in months if m["complete"]][:AVERAGED]

    def average(key: str) -> float | None:
        return round(sum(m[key] for m in last) / len(last), 2) if last else None

    return {"problem": problem, "months": months, "averaged": [m["month"] for m in last],
            "average_net_eur": average("net"), "average_expenses_eur": average("expenses")}

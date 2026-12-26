"""A bank's or a broker's file set beside an account's lines, for the owner to review (wi-patrimoine-imports).

``preview`` finds which line each title of the file is, and says what would change: it writes nothing. The lines the owner
keeps are merged into a snapshot by ``snapshot-add``. A title the file no longer has is shown, never removed by itself.
"""

from __future__ import annotations

import base64
import binascii
import datetime as dt

from .entries import base_snapshot
from .model import AccountKind, Group
from .routes import is_isin
from .snapshots import Snapshot
from .statements import Row, Statement, Unreadable, read

OFF = 0.01   # how far a line's value may be from its quantity times its price before the owner is told


def _content(body: dict) -> bytes:
    try:
        return base64.b64decode(str(body.get("content") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("content: the file, in base64") from None


def _same(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and " ".join(str(a).split()).casefold() == " ".join(str(b).split()).casefold()


class Matcher:
    """Which line of the owner's a title of the file is: by its ISIN (on the line, or in its price source), else by its
    code, else by its name. The account's own lines come first, then the others': one title has one name everywhere."""

    def __init__(self, lines: list[dict], account_id: str, codes: dict[str, str]):
        self.lines = sorted(lines, key=lambda ln: ln["account_id"] != account_id)
        self.mine = [ln for ln in lines if ln["account_id"] == account_id]
        self.codes = codes

    def _isin(self, ln: dict) -> str | None:
        return ln.get("isin") or self.codes.get(ln["instrument"])

    def name(self, row: Row) -> str | None:
        tests = (lambda ln: _same(self._isin(ln), row.isin) or _same(ln["instrument"], row.isin),
                 lambda ln: _same(ln["instrument"], row.ticker), lambda ln: _same(ln["instrument"], row.name))
        for test in tests:
            for ln in self.lines:
                known = self._isin(ln)
                if test(ln) and not (known and row.isin and not _same(known, row.isin)):
                    return ln["instrument"]
        return None

    def cash(self, currency: str) -> str:
        """The account's one cash line in this currency, whatever its name, else the currency's own."""
        held = [ln["instrument"] for ln in self.mine
                if ln["asset_class"] == "cash" and (ln.get("currency") or "EUR") == currency]
        return held[0] if len(held) == 1 else currency


def _named(row: Row, taken: set[str]) -> str:
    """The name of a title not held yet: its code, else the file's name for it, else its ISIN."""
    name = next((n.strip()[:64] for n in (row.ticker, row.name, row.isin) if n and n.strip()), "?")
    return row.isin if name in taken and row.isin else name


def _joined(rows: list[tuple[str, Row]]) -> list[tuple[str, Row]]:
    """One row per line: a title the file gives twice is held once, their quantities added."""
    out: dict[str, Row] = {}
    for name, row in rows:
        old = out.get(name)
        if old is None:
            out[name] = row
        elif old.quantity is not None and row.quantity is not None:
            old.unit_cost = None if None in (old.unit_cost, row.unit_cost) or not old.quantity + row.quantity else (
                (old.unit_cost * old.quantity + row.unit_cost * row.quantity) / (old.quantity + row.quantity))
            old.cost = None if None in (old.cost, row.cost) else old.cost + row.cost
            old.amount = None if None in (old.amount, row.amount) else old.amount + row.amount
            old.quantity += row.quantity
            old.notes.append("twice")
    return list(out.items())


def _priced(line: dict, row: Row, before: dict | None, currency: str, notes: list[str]) -> None:
    """The line's price: the file's, else its value over its quantity, else the last one, with its own date."""
    if row.price is not None:
        price = row.price
        worth = (row.quantity or 0.0) * price
        if row.amount is not None and currency == "EUR" and abs(worth - row.amount) > OFF * max(abs(row.amount), 1.0):
            notes.append("value")   # a bond quoted in percent, an amount in another currency
    elif row.amount is not None and row.quantity:
        price = row.amount / row.quantity
        notes.append("price-from-value")
    elif before is not None and before.get("price") is not None:
        line.update({k: before[k] for k in ("price", "currency", "price_source", "price_date") if before.get(k) is not None})
        notes.append("old-price")
        return
    else:
        notes.append("no-price")
        return
    line.update(price=round(price, 8), currency=currency)


def _cost(line: dict, row: Row, before: dict | None, currency: str, notes: list[str]) -> None:
    """What the line cost, in euros, when the file says it. More held than before at a cost it does not say: asked, and
    unknown until the owner gives it (the merge refuses to guess)."""
    cost = row.cost if row.cost is not None else row.unit_cost * row.quantity if row.unit_cost is not None else None
    if cost is not None and currency == "EUR":
        line["cost_basis"] = round(cost, 6)
        return
    if cost is not None:
        notes.append("cost-currency")
    if before and before.get("cost_basis") is not None and row.quantity > before["quantity"]:
        line["cost_basis"] = None
        notes.append("cost-asked")


def _change(row: Row, before: dict | None) -> str:
    if before is None:
        return "new"
    return "same" if row.quantity == before["quantity"] else "changed"


def _shown(before: dict | None) -> dict | None:
    keys = ("quantity", "price", "currency", "price_date", "cost_basis")
    return {k: before.get(k) for k in keys} if before else None


def _row(name: str, row: Row, before: dict | None, account, statement: Statement) -> dict | None:
    """One title as the page shows it: ``line`` is what ``snapshot-add`` takes, a missing quantity left to the owner."""
    notes = list(row.notes)
    currency = (row.currency or statement.currency or (before or {}).get("currency") or account.currency).upper()
    kind = "crypto" if account.kind is AccountKind.CRYPTO_WALLET else "equity"
    line = {"account_id": account.id, "instrument": name, "quantity": row.quantity,
            "asset_class": "cash" if row.cash else (before or {}).get("asset_class") or row.kind or kind,
            "price_source": f"relevé {statement.format}"}
    day = row.price_date or statement.date
    if day:
        line["price_date"] = day.isoformat()
    if row.cash:
        line.update(price=1.0, currency=currency)
        if row.quantity is None:
            notes.append("quantity-asked")
    elif row.quantity == 0.0:
        if before is None:
            return None
    else:
        _priced(line, row, before, currency, notes)
        _cost(line, row, before, currency, notes)
        if row.isin and is_isin(row.isin):
            line["isin"] = row.isin
        elif row.isin:
            notes.append("isin")
    return {"change": "gone" if row.quantity == 0.0 and not row.cash else _change(row, before), "label": row.name,
            "before": _shown(before), "line": line, "notes": notes}


def _rows(statement: Statement, lines: list[dict], account, codes: dict[str, str]) -> list[dict]:
    match = Matcher(lines, account.id, codes)
    named, taken = [], {ln["instrument"] for ln in lines}
    for row in statement.rows:
        currency = (row.currency or statement.currency or account.currency).upper()
        name = match.cash(currency) if row.cash else match.name(row)
        if name is None:
            same = next((n for n, r in named if r.isin and r.isin == row.isin), None)
            name = same or _named(row, taken)
            taken.add(name)
        named.append((name, row))
    mine = {ln["instrument"]: ln for ln in match.mine}
    out = [r for name, row in _joined(named) if (r := _row(name, row, mine.get(name), account, statement))]
    if statement.kind == "positions":
        there = {r["line"]["instrument"] for r in out}
        out += [{"change": "gone", "label": "", "before": _shown(ln), "notes": ["gone"],
                 "line": {"account_id": account.id, "instrument": name, "quantity": 0, "asset_class": ln["asset_class"]}}
                for name, ln in mine.items() if name not in there and ln["asset_class"] not in ("cash", "real_estate")]
    return out


def _day(body: dict, statement: Statement, snaps: list[Snapshot], today: dt.date) -> dt.date:
    """The snapshot's day: the owner's choice, else the file's, unless a later snapshot is there: the balance shows the
    latest one alone, so an older day would change nothing the owner sees."""
    if body.get("date"):
        return dt.date.fromisoformat(str(body["date"]))
    days = [d for d in (statement.date or today, snaps[-1].date if snaps else None) if d]
    return min(max(days), today)


def preview(group: Group, snaps: list[Snapshot], codes: dict[str, str], body: dict, today: dt.date) -> dict:
    """What the file of the body (``{account_id, content, statement?, date?}``, the content in base64) would change in that
    account: ``rows``, or ``why`` it is not read. ``codes``: the ISIN of each instrument with a European price source."""
    account = next((a for a in group.accounts if a.id == body.get("account_id")), None)
    if account is None:
        raise ValueError(f"unknown account {body.get('account_id')!r}")
    out = {"why": None, "columns": [], "statements": [], "statement": None, "rows": [], "notes": [], "skipped": []}
    try:
        found = read(_content(body))
    except Unreadable as e:
        return {**out, "why": e.code, "columns": e.columns}
    out["statements"] = [{"index": i, "hint": s.hint, "currency": s.currency, "kind": s.kind} for i, s in enumerate(found)]
    chosen = body.get("statement", 0 if len(found) == 1 else None)
    if chosen is None:
        return {**out, "why": "choose"}
    if not isinstance(chosen, int) or not 0 <= chosen < len(found):
        raise ValueError(f"statement: the file has {len(found)} account(s), numbered from 0")
    statement = found[chosen]
    day = _day(body, statement, snaps, today)
    base = base_snapshot(snaps, day)
    lines = [ln.model_dump(mode="json", exclude_none=True) for ln in (base.lines if base else group.positions)]
    return {**out, "statement": chosen, "format": statement.format, "kind": statement.kind, "account_id": account.id,
            "file_date": statement.date.isoformat() if statement.date else None, "date": day.isoformat(),
            "base": base.date.isoformat() if base else None, "rows": _rows(statement, lines, account, codes),
            "notes": statement.notes, "skipped": statement.skipped}

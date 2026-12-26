"""An OFX file (1.x, SGML whose values have no closing tag, or 2.x, XML): the ledger balance of each bank account, and
the positions and the cash of each investment account. The transactions are not read: a balance needs none."""

from __future__ import annotations

import datetime as dt
import html
import re

from .model import Row, Statement, Unreadable
from .values import number

TAG = re.compile(r"<(/?)([A-Za-z0-9._]+)[^<>]*?(/?)>([^<]*)")
CLASSES = {"POSSTOCK": "equity", "POSMF": "equity", "POSDEBT": "other", "POSOPT": "other", "POSOTHER": "other"}


class Node:
    """An OFX aggregate: its values by tag, and its own aggregates in the file's order."""

    def __init__(self, tag: str):
        self.tag = tag
        self.values: dict[str, str] = {}
        self.nodes: list[Node] = []

    def all(self, *tags: str) -> list[Node]:
        """The aggregates of these tags at any depth, in the file's order."""
        out, left = [], list(reversed(self.nodes))
        while left:
            node = left.pop()
            if node.tag in tags:
                out.append(node)
            left.extend(reversed(node.nodes))
        return out

    def value(self, tag: str) -> str | None:
        """The value of ``tag`` here, else in the first aggregate below that has it."""
        if tag in self.values:
            return self.values[tag]
        left = list(reversed(self.nodes))
        while left:
            node = left.pop()
            if tag in node.values:
                return node.values[tag]
            left.extend(reversed(node.nodes))
        return None


def is_ofx(text: str) -> bool:
    return re.search(r"<OFX>", text[:20_000], re.IGNORECASE) is not None


def _tree(text: str) -> Node:
    found = [(m[1], m[2].upper(), m[3], html.unescape(m[4]).strip()) for m in TAG.finditer(text)]
    closed = {tag for slash, tag, _, _ in found if slash}
    root = Node("")
    path = [root]
    for slash, tag, empty, value in found:
        if slash:
            if any(n.tag == tag for n in path[1:]):
                while path.pop().tag != tag:
                    pass
        elif value:
            path[-1].values.setdefault(tag, value)
        elif tag in closed and not empty:   # an SGML value left empty is never closed: it opens nothing
            path[-1].nodes.append(Node(tag))
            path.append(path[-1].nodes[-1])
    return root


def _number(node: Node | None, tag: str) -> float | None:
    text = node.value(tag) if node else None
    if text is None:
        return None
    return number(text, "," if text.rfind(",") > text.rfind(".") else ".")


def _day(text: str | None) -> dt.date | None:
    try:
        return dt.datetime.strptime((text or "")[:8], "%Y%m%d").date()
    except ValueError:
        return None


def _currency(node: Node, default: str | None) -> str | None:
    """The currency of a position: its own when the file says one (``CURRENCY``), else the statement's."""
    own = node.all("CURRENCY")
    return ((own[0].value("CURSYM") if own else None) or default or "").upper() or None


def _hint(node: Node) -> str:
    return (node.value("ACCTID") or "")[-4:]


def _bank(node: Node) -> Statement:
    ledger = next(iter(node.all("LEDGERBAL")), None)
    currency = (node.value("CURDEF") or "").upper() or None
    day = _day(ledger.value("DTASOF") if ledger else None) or _day(node.value("DTEND"))
    amount = _number(ledger, "BALAMT")
    return Statement("OFX", "balance", day, currency, _hint(node),
                     [Row(amount, price=1.0, currency=currency, price_date=day, cash=True)],
                     ([] if amount is not None else ["no-balance"]) + (["card"] if node.tag == "CCSTMTRS" else []))


def _positions(node: Node, titles: dict[str, Node]) -> Statement:
    day, currency = _day(node.value("DTASOF")), (node.value("CURDEF") or "").upper() or None
    out = Statement("OFX", "positions", day, currency, _hint(node))
    for n, held in enumerate(node.all(*CLASSES), start=1):
        units = _number(held, "UNITS")
        if units is None:
            out.skipped.append(n)
            continue
        code = held.value("UNIQUEID") or ""
        title = titles.get(code)
        isin = code.upper() if (held.value("UNIQUEIDTYPE") or "").upper() == "ISIN" else None
        out.rows.append(Row(
            units if (held.value("POSTYPE") or "LONG").upper() != "SHORT" else -abs(units),
            name=(title.value("SECNAME") if title else None) or code, isin=isin,
            ticker=title.value("TICKER") if title else None, price=_number(held, "UNITPRICE"),
            currency=_currency(held, currency), price_date=_day(held.value("DTPRICEASOF")) or day,
            amount=_number(held, "MKTVAL"), kind=CLASSES[held.tag]))
    cash = _number(next(iter(node.all("INVBAL")), None), "AVAILCASH")
    if cash is not None:
        out.rows.append(Row(cash, price=1.0, currency=currency, price_date=day, cash=True))
    if not node.all("INVPOSLIST"):
        out.kind = "balance"   # the cash alone: nothing says what is no longer held
        out.notes.append("no-positions")
        if cash is None:
            raise Unreadable("no-statement")
    return out


def read_ofx(text: str) -> list[Statement]:
    root = _tree(text)
    titles = {n.value("UNIQUEID") or "": n for n in root.all("SECINFO")}
    out = [_positions(n, titles) if n.tag == "INVSTMTRS" else _bank(n)
           for n in root.all("STMTRS", "CCSTMTRS", "INVSTMTRS")]
    if not out:
        raise Unreadable("no-statement")
    return out

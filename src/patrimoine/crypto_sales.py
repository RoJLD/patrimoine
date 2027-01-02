"""The gain of each crypto sale, as form 2086 counts it: arithmetic on what the owner entered, never advice or a filing.

``crypto_sales.yaml`` (format crypto-sales v1): ``{v: 1, operations: [{id, entity_id, date, kind, amount_eur, fees_eur,
portfolio_eur, label}]}``. A ``purchase`` is what was paid in legal money. A ``sale`` is against legal money, a good or a
service, never another crypto: its price before fees, its fees, and what all the cryptos were worth just before it.

The law (article 150 VH bis of the tax code) looks at the whole portfolio, not at the coin sold: a sale takes its price's
share of what the portfolio cost, and that part no longer counts in the next sales.
"""

from __future__ import annotations

import datetime as dt
import math
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from .formats import check_version

FILE = "crypto_sales.yaml"
RULES_CHECKED = dt.date(2027, 1, 2)   # the day the form and its notice were read
SOURCE = "Formulaire 2086 de 2026 (revenus 2025) et sa notice"
FIRST_DAY = dt.date(2019, 1, 1)       # the rules before this day were others
EXEMPT_UP_TO_EUR = 305.0              # a household's sales of one year, line 51


class OperationKind(str, Enum):
    PURCHASE = "purchase"
    SALE = "sale"


class CryptoOperation(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = ""
    entity_id: str
    date: dt.date
    kind: OperationKind
    amount_eur: float
    fees_eur: float = 0.0
    portfolio_eur: float | None = None
    label: str = ""


def check_operation(op: CryptoOperation, today: dt.date) -> None:
    """Refuse what the form could not hold."""
    numbers = [op.amount_eur, op.fees_eur, *([] if op.portfolio_eur is None else [op.portfolio_eur])]
    if not all(math.isfinite(n) for n in numbers) or op.amount_eur <= 0.0:
        raise ValueError("amount_eur: an amount above zero")
    if op.date > today:
        raise ValueError("date: not a day to come")
    if op.kind is OperationKind.PURCHASE:
        if op.fees_eur or op.portfolio_eur is not None:
            raise ValueError("a purchase has neither fees_eur nor portfolio_eur")
        return
    if op.date < FIRST_DAY:
        raise ValueError(f"date: a sale from {FIRST_DAY.isoformat()} on, other rules applied before")
    if not 0.0 <= op.fees_eur < op.amount_eur:
        raise ValueError("fees_eur: from zero to less than the price")
    if op.portfolio_eur is None or op.portfolio_eur < op.amount_eur:
        raise ValueError("portfolio_eur: what all the cryptos were worth just before the sale, the ones sold included")


def load_operations(path: str | Path) -> list[CryptoOperation]:
    p = Path(path)
    if not p.exists():
        return []
    raw = check_version(yaml.safe_load(p.read_text(encoding="utf-8")) or {}, "crypto-sales", str(p))
    return [CryptoOperation.model_validate(o) for o in raw.get("operations") or []]


def sales(operations: list[CryptoOperation]) -> list[dict]:
    """Each sale with the amounts of the form's lines (their numbers in the keys' comments), oldest first. Operations of
    one day count in the order they were entered."""
    paid = used = 0.0
    out = []
    for op in sorted(operations, key=lambda o: o.date):
        if op.kind is OperationKind.PURCHASE:
            paid += op.amount_eur
            continue
        left = paid - used
        share = left * op.amount_eur / op.portfolio_eur
        net = op.amount_eur - op.fees_eur
        out.append({
            "id": op.id, "date": op.date.isoformat(), "label": op.label,   # 211
            "portfolio_eur": round(op.portfolio_eur, 2),                   # 212
            "price_eur": round(op.amount_eur, 2),                          # 213, and 217 without a cash adjustment
            "fees_eur": round(op.fees_eur, 2),                             # 214
            "net_eur": round(net, 2),                                      # 215, and 218 without a cash adjustment
            "paid_eur": round(paid, 2),                                    # 220
            "used_eur": round(used, 2),                                    # 221
            "cost_left_eur": round(left, 2),                               # 223
            "cost_share_eur": round(share, 2),
            "gain_eur": round(net - share, 2),                             # 224
            "no_purchase": paid == 0.0,
        })
        used += share
    return out


def by_year(rows: list[dict]) -> list[dict]:
    """Each year's totals, latest first: the sales (line 51), the gain or loss (line 52), its box, and whether the sales
    stay within the exemption. The owner's own sales alone: the exemption is counted on the whole household."""
    out = []
    for year in sorted({r["date"][:4] for r in rows}, reverse=True):
        mine = [r for r in rows if r["date"].startswith(year)]
        total, gain = round(sum(r["net_eur"] for r in mine), 2), round(sum(r["gain_eur"] for r in mine), 2)
        exempt = total <= EXEMPT_UP_TO_EUR
        out.append({"year": int(year), "sales": len(mine), "total_eur": total, "gain_eur": gain, "exempt": exempt,
                    "box": None if exempt or gain == 0.0 else "3AN" if gain > 0.0 else "3BN"})
    return out


def crypto_sales_view(operations: list[CryptoOperation], root: str) -> dict:
    mine = [o for o in operations if o.entity_id == root]
    rows = sales(mine)
    return {"root_id": root, "sales": rows, "years": by_year(rows), "source": SOURCE, "checked": RULES_CHECKED.isoformat(),
            "operations": [o.model_dump(mode="json", include=set(CryptoOperation.model_fields))
                           for o in sorted(mine, key=lambda o: o.date, reverse=True)]}

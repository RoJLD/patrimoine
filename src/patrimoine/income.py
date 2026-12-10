"""Income received and goals (spec-patrimoine-app-v1 §2, §6): figures and arithmetic, never a forecast or advice.

``income.yaml`` (format income v1): ``{v: 1, income: [{date, entity_id, kind, amount, currency, label}]}``.
``goals.yaml`` (format goals v1): ``{v: 1, goals: [{id, label, target_net_worth_eur, by}]}``.
"""

from __future__ import annotations

import datetime as dt
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from .consolidate import effective_ownership
from .formats import check_version
from .model import Group
from .valuation import FxConverter


class IncomeKind(str, Enum):
    DIVIDEND = "dividend"
    RENT = "rent"
    INTEREST = "interest"
    OTHER = "other"


class IncomeRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    date: dt.date
    entity_id: str
    kind: IncomeKind
    amount: float
    currency: str = "EUR"
    label: str = ""


class Goal(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    label: str
    target_net_worth_eur: float
    by: dt.date


def _load(path: str | Path, fmt: str, key: str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    raw = check_version(yaml.safe_load(p.read_text(encoding="utf-8")) or {}, fmt, str(p))
    return list(raw.get(key) or [])


def load_income(path: str | Path) -> list[IncomeRecord]:
    return [IncomeRecord.model_validate(x) for x in _load(path, "income", "income")]


def load_goals(path: str | Path) -> list[Goal]:
    return [Goal.model_validate(x) for x in _load(path, "goals", "goals")]


def monthly(records: list[IncomeRecord], group: Group, root: str, fx: FxConverter) -> list[dict]:
    """Per month (``YYYY-MM``, oldest first): the total attributable to ``root`` (each entity's income weighted by
    its effective ownership), by kind, and each entity's own total, in EUR."""
    known = group.entity_ids()
    months: dict[str, dict] = {}
    for r in records:
        if r.entity_id not in known:
            raise ValueError(f"income {r.date} {r.label!r}: unknown entity {r.entity_id!r}")
        eur = fx.to_eur(r.amount, r.currency)
        w = effective_ownership(group, root, r.entity_id)
        m = months.setdefault(r.date.strftime("%Y-%m"), {"total_eur": 0.0, "by_kind": {}, "by_entity": {}})
        m["total_eur"] += w * eur
        m["by_kind"][r.kind.value] = m["by_kind"].get(r.kind.value, 0.0) + w * eur
        m["by_entity"][r.entity_id] = m["by_entity"].get(r.entity_id, 0.0) + eur
    out = []
    for month in sorted(months):
        m = months[month]
        out.append({"month": month, "total_eur": round(m["total_eur"], 2),
                    "by_kind": {k: round(v, 2) for k, v in m["by_kind"].items()},
                    "by_entity": {k: round(v, 2) for k, v in m["by_entity"].items()}})
    return out


def months_between(start: dt.date, end: dt.date) -> int:
    """Whole months from ``start`` to ``end`` (0 when ``end`` is not after ``start``)."""
    n = (end.year - start.year) * 12 + (end.month - start.month) - (1 if end.day < start.day else 0)
    return max(0, n)


def progress(goal: Goal, net_worth_eur: float, today: dt.date) -> dict:
    """Where a goal stands: the gap to its target, the months left, and the constant monthly amount and rate that
    would close it by its date. Arithmetic on the figures given: not a forecast, not advice."""
    gap = goal.target_net_worth_eur - net_worth_eur
    months = months_between(today, goal.by)
    out = {"id": goal.id, "label": goal.label, "target_net_worth_eur": goal.target_net_worth_eur,
           "by": goal.by.isoformat(), "net_worth_eur": round(net_worth_eur, 2), "gap_eur": round(gap, 2),
           "months_left": months, "reached": gap <= 0.0, "monthly_amount_eur": None, "monthly_rate": None}
    if gap > 0.0 and months > 0:
        out["monthly_amount_eur"] = round(gap / months, 2)
        if net_worth_eur > 0.0:
            out["monthly_rate"] = round((goal.target_net_worth_eur / net_worth_eur) ** (1.0 / months) - 1.0, 6)
    return out

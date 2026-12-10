"""Loans with a constant-payment schedule (spec-patrimoine-app-v1 §2, §6).

Payment ``i`` (1..months) falls due ``i`` months after ``start``; the principal left at a date is what remains once
every payment due on or before it is paid. A loan's principal left becomes a liability of the snapshot at that date.
Indicative: no insurance, fees or early repayment are modelled.
"""

from __future__ import annotations

import calendar
import datetime as dt
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

from .formats import check_version
from .model import Liability


def add_months(d: dt.date, n: int) -> dt.date:
    """``d`` moved ``n`` months, the day clamped to the month's last (31 January + 1 month = 28 or 29 February)."""
    y, m = divmod(d.month - 1 + n, 12)
    year, month = d.year + y, m + 1
    return dt.date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


class Loan(BaseModel):
    model_config = ConfigDict(extra="allow")   # a tolerant reader keeps what it does not know

    id: str
    entity_id: str
    label: str
    principal: float
    annual_rate: float          # 0.035 for 3.5 %
    months: int
    start: dt.date
    currency: str = "EUR"

    @field_validator("principal")
    @classmethod
    def _positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("principal must be positive")
        return v

    @field_validator("months")
    @classmethod
    def _months(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("months must be positive")
        return v

    @field_validator("annual_rate")
    @classmethod
    def _rate(cls, v: float) -> float:
        if not 0.0 <= v < 1.0:
            raise ValueError("annual_rate is a fraction in [0, 1)")
        return v

    @property
    def monthly_rate(self) -> float:
        return self.annual_rate / 12.0

    def payment(self) -> float:
        """The constant monthly payment (principal and interest)."""
        r, n = self.monthly_rate, self.months
        if r == 0.0:
            return self.principal / n
        return self.principal * r / (1.0 - (1.0 + r) ** -n)

    def payments_made(self, at: dt.date) -> int:
        """How many payments fall due on or before ``at``."""
        if at < add_months(self.start, 1):
            return 0
        k = (at.year - self.start.year) * 12 + (at.month - self.start.month)
        if add_months(self.start, k) > at:
            k -= 1
        return max(0, min(k, self.months))

    def remaining(self, at: dt.date) -> float:
        """The principal left at ``at`` (0 once the last payment is due)."""
        k = self.payments_made(at)
        if k >= self.months:
            return 0.0
        r, p = self.monthly_rate, self.payment()
        if r == 0.0:
            return round(self.principal - p * k, 2)
        growth = (1.0 + r) ** k
        return round(max(0.0, self.principal * growth - p * (growth - 1.0) / r), 2)

    def schedule(self) -> list[dict]:
        """Every payment: its number, date, amount, interest, principal repaid and the principal left after it."""
        rows, left, r, p = [], self.principal, self.monthly_rate, self.payment()
        for i in range(1, self.months + 1):
            interest = left * r
            repaid = p - interest if i < self.months else left
            left = max(0.0, left - repaid)
            rows.append({"n": i, "date": add_months(self.start, i).isoformat(), "payment": round(interest + repaid, 2),
                         "interest": round(interest, 2), "principal": round(repaid, 2), "remaining": round(left, 2)})
        return rows

    def end(self) -> dt.date:
        return add_months(self.start, self.months)

    def as_liability(self, at: dt.date) -> Liability:
        return Liability(id=self.id, entity_id=self.entity_id, label=self.label, amount=self.remaining(at),
                         currency=self.currency)


def load_loans(path: str | Path) -> list[Loan]:
    """``loans.yaml`` (format loans v1: ``{v: 1, loans: [...]}``); none when the file is absent."""
    p = Path(path)
    if not p.exists():
        return []
    raw = check_version(yaml.safe_load(p.read_text(encoding="utf-8")) or {}, "loans", str(p))
    return [Loan.model_validate(x) for x in raw.get("loans") or []]

"""The owner's own money matters: the safety reserve, the age and the quarters of retirement, and
what a year's tax return needs. Arithmetic on the owner's figures and a list to check: never advice, never a filing.

``personal.yaml`` (format personal v1): ``{v: 1, personal: {monthly_expenses_eur, reserve_months, birth_date, quarters,
quarters_on}}``, each one optional. Only the root entity is looked at, when it is a person: a company files its own return.
"""

from __future__ import annotations

import datetime as dt
import math
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from .datahome import write_atomic
from .formats import KNOWN, check_version
from .income import IncomeKind, IncomeRecord, months_between
from .loans import add_months
from .market import Rates, frozen
from .model import AccountKind, AssetClass, EntityKind, Group
from .snapshots import Snapshot
from .valuation import FxConverter

FILE = "personal.yaml"

# The day these rules were last compared with their sources, and the sources.
RULES_CHECKED = dt.date(2027, 1, 2)
RETIREMENT_SOURCE = "Circulaire Cnav 2026-07 (loi n° 2025-1403), retraites à partir du 1er septembre 2026"
TAX_SOURCE = "Formulaires 2042, 2042 C, 2086 et 3916 de 2026 (revenus 2025)"

# Born from this day on: the legal age (years, months) and the quarters asked for the full rate. General case only:
# no early leave (long career, disability, hardship), no special scheme.
GENERATIONS: tuple[tuple[dt.date, tuple[int, int], int], ...] = (
    (dt.date(1961, 9, 1), (62, 3), 169),
    (dt.date(1962, 1, 1), (62, 6), 169),
    (dt.date(1963, 1, 1), (62, 9), 170),
    (dt.date(1965, 4, 1), (63, 0), 171),
    (dt.date(1966, 1, 1), (63, 3), 172),
    (dt.date(1967, 1, 1), (63, 6), 172),
    (dt.date(1968, 1, 1), (63, 9), 172),
    (dt.date(1969, 1, 1), (64, 0), 172),
)
FULL_RATE_AGE = 67   # the full rate whatever the quarters


class Personal(BaseModel):
    model_config = ConfigDict(extra="allow")

    monthly_expenses_eur: float | None = None
    reserve_months: float | None = None
    birth_date: dt.date | None = None
    quarters: int | None = None
    quarters_on: dt.date | None = None


FIELDS = tuple(Personal.model_fields)


def _raw(path: Path) -> dict:
    if not path.exists():
        return {}
    return dict(check_version(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, "personal", str(path)))


def load_personal(path: str | Path) -> Personal:
    return Personal.model_validate(_raw(Path(path)).get("personal") or {})


def set_personal(data: Path, body: dict, today: dt.date) -> dict:
    """Write the fields of ``body`` into ``personal.yaml``; null clears one, a field not given stays. Quarters given
    without their day are those of today."""
    unknown = sorted(set(body) - set(FIELDS))
    if unknown:
        raise ValueError(f"unknown field {', '.join(unknown)}: one of {', '.join(FIELDS)}")
    given = dict(body)
    if given.get("quarters") is not None and given.get("quarters_on") is None:
        given["quarters_on"] = today.isoformat()
    raw = _raw(data / FILE)
    p = Personal.model_validate({**(raw.get("personal") or {}), **given})
    for name in ("monthly_expenses_eur", "reserve_months"):
        v = getattr(p, name)
        if v is not None and not (math.isfinite(v) and v > 0.0):
            raise ValueError(f"{name}: a number above zero")
    if p.quarters is not None and not 0 <= p.quarters <= 300:
        raise ValueError("quarters: a count from 0 to 300")
    if p.birth_date is not None and p.birth_date >= today:
        raise ValueError("birth_date: a day in the past")
    if p.quarters_on is not None and p.quarters_on > today:
        raise ValueError("quarters_on: not a day to come")
    kept = p.model_dump(exclude_none=True)
    write_atomic(data / FILE, yaml.safe_dump({**raw, "v": KNOWN["personal"], "personal": kept},
                                             sort_keys=False, allow_unicode=True), private=True)
    return {"saved": sorted(given)}


def _cash(snap: Snapshot, accounts: set[str]) -> float:
    """The cash lines of ``accounts`` in a snapshot, in EUR at its own rates."""
    fx = Rates(frozen(snap.fx, snap.fx_from, snap.date))
    return sum(fx.to_eur(ln.quantity * ln.price, ln.currency) for ln in snap.lines
               if ln.account_id in accounts and ln.asset_class is AssetClass.CASH)


def reserve(p: Personal, group: Group, root: str, snap: Snapshot | None) -> dict:
    """The cash in the root's own bank accounts at the latest snapshot, in months of the expenses the owner gave, and the
    gap to the number of months the owner chose. Neither figure is suggested."""
    accounts = {a.id: a.label for a in group.accounts_of(root) if a.kind is AccountKind.BANK}
    cash = _cash(snap, set(accounts)) if snap is not None else None
    spent, months = p.monthly_expenses_eur, p.reserve_months
    target = spent * months if spent and months else None
    return {
        "as_of": snap.date.isoformat() if snap else None, "accounts": list(accounts.values()),
        "cash_eur": None if cash is None else round(cash, 2), "monthly_expenses_eur": spent,
        "months_covered": round(cash / spent, 1) if cash is not None and spent else None,
        "target_months": months, "target_eur": None if target is None else round(target, 2),
        "gap_eur": round(target - cash, 2) if target is not None and cash is not None else None,
    }


def retirement(p: Personal, today: dt.date) -> dict:
    """The legal age of the owner's generation, the quarters asked and those left, and how many there would be at that age
    with four a year from the day of the count. Today's rules, which may change: a date, never an amount."""
    out: dict = {"known": False, "source": RETIREMENT_SOURCE, "checked": RULES_CHECKED.isoformat()}
    if p.birth_date is None:
        return {**out, "reason": "no-birth-date"}
    rule = next((g for g in reversed(GENERATIONS) if p.birth_date >= g[0]), None)
    if rule is None:
        return {**out, "reason": "older-generation"}
    _, (years, months), asked = rule
    legal = add_months(p.birth_date, years * 12 + months)
    out.update(known=True, reason=None, legal_age={"years": years, "months": months}, legal_on=legal.isoformat(),
               months_to_legal=months_between(today, legal), quarters_asked=asked, full_rate_age=FULL_RATE_AGE,
               full_rate_on=add_months(p.birth_date, FULL_RATE_AGE * 12).isoformat(),
               quarters=p.quarters, quarters_on=None, quarters_left=None, quarters_at_legal=None)
    if p.quarters is not None:
        on = p.quarters_on or today
        out.update(quarters_on=on.isoformat(), quarters_left=max(0, asked - p.quarters),
                   quarters_at_legal=p.quarters + months_between(on, legal) // 3)
    return out


def tax_return(group: Group, root: str, records: list[IncomeRecord], fx: FxConverter, year: int) -> dict:
    """What the return on ``year``'s income needs: the totals of the income entered for the root itself, each with its
    box, and the papers and forms its accounts call for. To compare with the bank's own statement, which wins."""
    totals: dict[IncomeKind, float] = {}
    for r in records:
        if r.entity_id == root and r.date.year == year:
            totals[r.kind] = totals.get(r.kind, 0.0) + fx.to_eur(r.amount, r.currency)
    boxes = {IncomeKind.DIVIDEND: "2DC", IncomeKind.INTEREST: "2TR"}
    income = [{"kind": k.value, "total_eur": round(totals[k], 2), "box": boxes.get(k)} for k in IncomeKind if k in totals]
    kinds = {k: [a.label for a in group.accounts_of(root) if a.kind is k] for k in AccountKind}
    wallets, pea = kinds[AccountKind.CRYPTO_WALLET], kinds[AccountKind.PEA]
    held = kinds[AccountKind.BANK] + kinds[AccountKind.CTO] + pea
    checks = [
        {"id": "bank-statement", "accounts": held},
        {"id": "securities-sold", "accounts": kinds[AccountKind.CTO]},
        {"id": "pea-withdrawal", "accounts": pea},
        {"id": "crypto-sold", "accounts": wallets},
        {"id": "accounts-abroad", "accounts": held + wallets},
        {"id": "rents", "accounts": kinds[AccountKind.REAL_ESTATE]},
    ]
    return {"year": year, "income": income, "checks": [c for c in checks if c["accounts"]],
            "source": TAX_SOURCE, "checked": RULES_CHECKED.isoformat()}


def check_person(group: Group, root: str) -> None:
    """Refuse a company: it files a return of its own."""
    if next(e.kind for e in group.entities if e.id == root) is not EntityKind.PERSONNE_PHYSIQUE:
        raise ValueError(f"{root!r} is not a person: name one with --root")


def personal_view(p: Personal, group: Group, root: str, snap: Snapshot | None, records: list[IncomeRecord],
                  fx: FxConverter, today: dt.date) -> dict:
    """The three parts, for the root when it is a person; the tax return is the one on last year's income."""
    check_person(group, root)
    return {"root_id": root, "entered": p.model_dump(mode="json", include=set(FIELDS)),
            "reserve": reserve(p, group, root, snap), "retirement": retirement(p, today),
            "tax_return": tax_return(group, root, records, fx, today.year - 1)}

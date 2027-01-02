"""The latent tax of what is held now (wi-patrimoine-pea-tax): the latest snapshot at its frozen prices, as the Bilan
shows it; without any, the positions of ``group.yaml`` at today's prices. An order of magnitude, never advice.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .consolidate import consolidate
from .loader import load_tax_rules
from .loans import load_loans
from .market import Rates, frozen, price_source, rates
from .model import Group
from .snapshots import group_at, load_snapshots
from .tax import RATES_CHECKED, TaxLine, TaxReport, compute_latent_tax
from .valuation import FxConverter, PriceSource


def latent_tax(data: Path, group: Group, root: str, offline: bool,
               today: dt.date) -> tuple[TaxReport, PriceSource, FxConverter, str | None]:
    """The report, the prices and the rates it used, and the day of the snapshot it is of (None without one)."""
    snaps, as_of = load_snapshots(data), None
    if snaps:
        s = snaps[-1]
        group = group_at(group, s, load_loans(data / "loans.yaml"))
        source, fx, as_of = s.prices(), Rates(frozen(s.fx, s.fx_from, s.date)), s.date.isoformat()
    else:
        source, fx = price_source(data, offline), rates(data, offline)
    net = consolidate(group, root, source, fx).net_worth_eur
    rules = load_tax_rules(data / "tax_rules.yaml")
    return compute_latent_tax(group, root, source, fx, rules, net, today), source, fx, as_of


def line_json(x: TaxLine) -> dict:
    return {"label": x.label, "account": x.account, "asset_class": x.asset_class.value, "regime": x.regime.value,
            "gain_eur": round(x.gain_eur, 2), "rate": x.rate, "tax_eur": round(x.tax_eur, 2), "notes": list(x.notes),
            "basis": None if x.basis is None else {
                "text": x.basis.text, "articles": list(x.basis.articles), "checked": RATES_CHECKED.isoformat()}}

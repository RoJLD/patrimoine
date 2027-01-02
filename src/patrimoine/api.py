"""The engine's JSON verbs, which the app's server calls (spec-patrimoine-app-v1 §4, §6).

``patrimoine api <verb> [--data DIR] [--root ID] [--offline] [--at DATE]`` prints one JSON document on stdout;
a write verb (``WRITES``) reads its JSON on stdin. Every figure is computed here, never in the app. ``import-read`` reads
a file on stdin too, and writes nothing. Read only, except the writes: ``snapshot-add`` and ``snapshot-refresh`` write one snapshot file, ``account-add``, ``account-set``, ``income-add``, ``goal-set``, ``loan-set`` and the three
``*-remove`` their file (``entries``), all in the data folder. ``snapshot-add`` and ``accounts`` also keep the shares told
to the owner's other apps up to date in the common folder, when there is one (``positions``).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from pydantic import ValidationError

from .allocation import compute_drift
from .budget import savings
from .collect import common_root, load_mode, read_feed, set_mode, status, wanted, write_wants
from .consolidate import ConsolidatedReport, consolidate
from .crypto_sales import FILE as CRYPTO_SALES
from .crypto_sales import crypto_sales_view, load_operations
from .defi import config as defi_config
from .defi import reading as defi_reading
from .entries import (
    add_account,
    add_crypto_operation,
    add_income,
    base_snapshot,
    is_fresh,
    merge_lines,
    remove_crypto_operation,
    remove_goal,
    remove_income,
    remove_loan,
    set_account,
    set_goal,
    set_loan,
)
from .exposure import ExposureReport, compute_exposure
from .imports import preview
from .income import load_goals, load_income, monthly, progress
from .latent import latent_tax, line_json
from .loader import (
    SourceRoutes,
    load_assumptions,
    load_group,
    load_limits,
    load_sources,
    load_target,
)
from .loans import load_loans
from .market import Rates, frozen, price_source, prices_now, rates
from .model import AccountKind, AssetClass, Group, Liability
from .personal import FILE as PERSONAL
from .personal import check_person, load_personal, personal_view, set_personal
from .positions import share
from .risk import compute_risk
from .routes import set_route
from .snapshots import Snapshot, capture, history, load_snapshots, one_price, save_snapshot, value
from .valuation import PriceUnavailable, ProvenanceSource


def _report_json(r: ConsolidatedReport, group: Group) -> dict:
    names = {e.id: e.name for e in group.entities}
    return {
        "root_id": r.root_id,
        "net_worth_eur": round(r.net_worth_eur, 2),
        "gross_assets_eur": round(r.gross_assets_eur, 2),
        "liabilities_eur": round(r.liabilities_eur, 2),
        "by_entity": [{"id": k, "name": names.get(k, k), "net_eur": round(v, 2)} for k, v in r.by_entity.items()],
        "by_asset_class": {k.value: round(v, 2) for k, v in r.by_asset_class.items()},
        "by_liquidity": {k.value: round(v, 2) for k, v in r.by_liquidity.items()},
        "by_currency": {k: round(v, 2) for k, v in r.by_currency.items()},
    }


def _latest(data: Path, group: Group, root: str, offline: bool, today: dt.date) -> tuple[ConsolidatedReport, dict]:
    """The latest snapshot at its frozen prices; without any, today's group.yaml positions priced now. A line without a
    price or a rate is then left out and named (``unpriced``), and the figures say that they are not ``complete``."""
    snaps = load_snapshots(data)
    loans = load_loans(data / "loans.yaml")
    if snaps:
        s = snaps[-1]
        prov = {ln.instrument: {"source": ln.price_source, "date": (ln.price_date or s.date).isoformat()}
                for ln in s.lines}
        fx = Rates(frozen(s.fx, s.fx_from, s.date))
        return (value(group, s, root, loans, fx),
                {"as_of": s.date.isoformat(), "from": "snapshot", "provenance": prov, **_state(None, fx)})
    source, fx = price_source(data, offline), rates(data, offline)
    g = group
    if loans:
        listed = {x.id for x in group.liabilities}
        g = group.model_copy(update={"liabilities": list(group.liabilities)
                                     + [ln.as_liability(today) for ln in loans if ln.id not in listed]})
    report = consolidate(g, root, source, fx, partial=True)
    prov = ({k: {"source": v, "date": source.dates.get(k, today).isoformat()} for k, v in source.provenance.items()}
            if isinstance(source, ProvenanceSource) else
            {p.instrument: {"source": "manuel", "date": today.isoformat()} for p in group.positions})
    for line in report.unpriced:
        prov.pop(line.name, None)
    return report, {"as_of": today.isoformat(), "from": "group.yaml", "provenance": prov, **_state(report, fx)}


def _state(report: ConsolidatedReport | None, fx: Rates) -> dict:
    """What the figures rest on: the lines left out of them (none in a snapshot), and each rate with its origin."""
    unpriced = [{"name": x.name, "reason": x.reason} for x in report.unpriced] if report else []
    return {"complete": not unpriced, "unpriced": unpriced, "rates": fx.used}


NOTE = "Calcul indicatif à partir de tes données : pas un conseil, aucun ordre."


@dataclass
class Ctx:
    """What every verb reads: the data folder, the group and its root, the day, the price mode."""

    data: Path
    group: Group
    root: str
    today: dt.date
    offline: bool = False
    stdin: IO[str] | None = None
    schedule: bool = False

    def latest(self) -> tuple[ConsolidatedReport, dict]:
        return _latest(self.data, self.group, self.root, self.offline, self.today)

    def loans(self) -> list:
        return load_loans(self.data / "loans.yaml")


def _summary(c: Ctx) -> dict:
    report, meta = c.latest()
    return {**meta, **_report_json(report, c.group), "note": NOTE}


def _history(c: Ctx) -> dict:
    return {"root_id": c.root, "points": history(c.group, load_snapshots(c.data), c.root, c.loans()), "note": NOTE}


def _weights(split: dict, base: float) -> dict:
    return {getattr(k, "value", k): round(v / base, 6) for k, v in split.items()}


def _allocation(c: Ctx) -> dict:
    report, meta = c.latest()
    base = report.gross_assets_eur or 1.0
    weights = {"by_asset_class": _weights(report.by_asset_class, base),
               "by_currency": _weights(report.by_currency, base),
               "by_liquidity": _weights(report.by_liquidity, base)}
    out = {**meta, "gross_assets_eur": round(report.gross_assets_eur, 2), "weights": weights, "drift": None,
           "note": NOTE}
    if (c.data / "target.yaml").exists():
        drift = compute_drift(report, load_target(c.data / "target.yaml"))
        out["drift"] = [{"asset_class": d.asset_class.value, "actual_weight": round(d.actual_weight, 6),
                         "target_weight": round(d.target_weight, 6), "drift_pp": round(d.drift_pp, 4),
                         "gap_eur": round(d.delta_eur, 2)} for d in drift.drifts]
    return out


def _share(x: float | None) -> float | None:
    return None if x is None else round(x, 6)


def _exposure_json(e: ExposureReport) -> dict:
    vol = e.volatility
    return {
        "gross_assets_eur": round(e.gross_assets_eur, 2), "net_worth_eur": round(e.net_worth_eur, 2),
        "market": {"eur": round(e.market_eur, 2), "of_gross": _share(e.market_of_gross), "of_net": _share(e.market_of_net)},
        "by_class": {k.value: round(v, 2) for k, v in e.by_class.items()},
        "debt_by_class": {k.value: round(v, 2) for k, v in e.debt_by_class.items()},
        "top_lines": [{"instrument": x.instrument, "asset_class": x.asset_class.value, "eur": round(x.eur, 2),
                       "of_gross": _share(x.share_of_gross)} for x in e.top_lines],
        "foreign_currency_of_gross": _share(e.foreign_currency_of_gross),
        "stress": [{"id": s.id, "label": s.label, "change_eur": round(s.change_eur, 2), "change_of_net": _share(s.change_of_net),
                    "net_worth_after_eur": round(s.net_worth_after_eur, 2),
                    "by_class": {k.value: round(v, 2) for k, v in s.by_class.items()},
                    "unshocked": [k.value for k in s.unshocked]} for s in e.stress],
        "scenarios_from": "default" if e.default_scenarios else "risk_model.yaml",
        "volatility": None if vol is None else {
            "eur": round(vol.eur, 2), "of_net": _share(vol.of_net), "undiversified_eur": round(vol.undiversified_eur, 2),
            "contributions": {k.value: _share(v) for k, v in vol.contributions.items()}, "assumed_one": vol.assumed_one},
        "vols_missing": [k.value for k in e.vols_missing],
    }


def _exposure(c: Ctx) -> dict:
    """The whole risk: what moves with the markets added up, the largest lines, the shocks, the declared limits."""
    report, meta = c.latest()
    out = {**meta, **_exposure_json(compute_exposure(report, load_assumptions(c.data / "risk_model.yaml"))), "limits": None,
           "note": "Chocs et volatilités supposés, pas prévus. Calcul indicatif : pas un conseil, aucun ordre."}
    if (c.data / "limits.yaml").exists():
        out["limits"] = [{"kind": k.kind.value, "label": k.label, "limit": k.limit, "actual": round(k.actual, 6),
                          "breached": k.breached} for k in compute_risk(report, load_limits(c.data / "limits.yaml")).checks]
    return out


def _loan_row(ln, today: dt.date, schedule: bool) -> dict:
    row = {"id": ln.id, "entity_id": ln.entity_id, "label": ln.label, "currency": ln.currency,
           "principal": ln.principal, "annual_rate": ln.annual_rate, "months": ln.months,
           "start": ln.start.isoformat(), "end": ln.end().isoformat(), "payment": round(ln.payment(), 2),
           "payments_made": ln.payments_made(today), "remaining": ln.remaining(today)}
    if schedule:
        row["schedule"] = ln.schedule()
    return row


def _loans(c: Ctx) -> dict:
    return {"as_of": c.today.isoformat(), "loans": [_loan_row(ln, c.today, c.schedule) for ln in c.loans()],
            "note": NOTE}


def _income(c: Ctx) -> dict:
    """The monthly totals, and every record as entered (file order): what the page lists and removes."""
    records = load_income(c.data / "income.yaml")
    months = monthly(records, c.group, c.root, rates(c.data, c.offline))
    return {"root_id": c.root, "months": months,
            "records": [r.model_dump(mode="json", exclude_none=True) for r in records], "note": NOTE}


def _goals(c: Ctx) -> dict:
    report, meta = c.latest()
    goals = [progress(g, report.net_worth_eur, c.today) for g in load_goals(c.data / "goals.yaml")]
    return {"as_of": meta["as_of"], "complete": meta["complete"], "unpriced": meta["unpriced"], "goals": goals, "savings": savings(),
            "note": "Arithmétique sur tes chiffres : pas une prévision, pas un conseil."}


def _cash_before_snapshots(c: Ctx) -> Snapshot | None:
    """The cash ``group.yaml`` holds in the root's bank accounts, as a snapshot of today at the typed prices, never saved.
    None when there is none, or when a line has no typed price or no rate: a total short of a line is not shown."""
    banks = {a.id for a in c.group.accounts_of(c.root) if a.kind is AccountKind.BANK}
    lines = [p.model_dump(mode="json") for p in c.group.positions if p.account_id in banks and p.asset_class is AssetClass.CASH]
    try:
        return capture(c.group, c.today, price_source(c.data, offline=True), rates(c.data, c.offline), lines) if lines else None
    except (KeyError, PriceUnavailable):
        return None


def _personal(c: Ctx) -> dict:
    """The reserve, the retirement and the tax return's list (``personal``), from the latest snapshot, else from
    ``group.yaml``: no price is asked."""
    snaps = load_snapshots(c.data)
    view = personal_view(load_personal(c.data / PERSONAL), c.group, c.root, snaps[-1] if snaps else _cash_before_snapshots(c),
                         load_income(c.data / "income.yaml"), rates(c.data, c.offline), c.today)
    return {**view, "note": NOTE}


def _crypto_sales(c: Ctx) -> dict:
    """The gain of each crypto sale of the root and each year's totals (``crypto_sales``): no price is asked."""
    check_person(c.group, c.root)
    return {**crypto_sales_view(load_operations(c.data / CRYPTO_SALES), c.root), "note": NOTE}


def _body(c: Ctx) -> dict:
    body = json.load(c.stdin) if c.stdin is not None else {}
    if not isinstance(body, dict):
        raise TypeError("the body is a JSON object")
    return body


def _merged(c: Ctx, day: dt.date, given: list | None) -> tuple[list[dict], Rates, Snapshot | None]:
    """The lines of a merge, its FX rates and its base snapshot (none: the group's positions, priced now)."""
    if not given:
        raise ValueError("merge takes the lines to merge")
    fx = rates(c.data, c.offline)
    base = base_snapshot(load_snapshots(c.data), day)
    if base is None:
        return merge_lines([p.model_dump(mode="json") for p in c.group.positions], given), fx, None
    start = [ln.model_dump(mode="json", exclude_none=True) for ln in base.lines]
    # the base's own rates for its date, today's for another date; each fills the other's gaps
    of_base = frozen(base.fx, base.fx_from, base.date)
    return merge_lines(start, given), fx.after(of_base) if base.date == day else fx.before(of_base), base


def _frozen_liabilities(c: Ctx, body: dict, base: Snapshot | None, loans: list) -> list[Liability]:
    """What a snapshot freezes: the body's own list ([] for none), else a merge's base's, else the group's current
    ones less the loans (a loan's principal left is added at valuation, never frozen here)."""
    if "liabilities" in body:
        return [Liability.model_validate(x) for x in body["liabilities"] or []]
    if base is not None:
        return list(base.liabilities)
    return [x for x in c.group.liabilities if x.id not in {ln.id for ln in loans}]


def _snapshot_add(c: Ctx) -> dict:
    """One snapshot from stdin's JSON (``{date?, lines?, liabilities?, merge?}``), priced now where a line has none.

    With ``merge: true`` (an account's form), ``lines`` are merged into the snapshot the date starts from (its own,
    else the latest before it, else the group's positions): a line replaces the line of the same account and
    instrument, a quantity of 0 removes it, every other line keeps its frozen price, source and price date."""
    body = _body(c)
    day = dt.date.fromisoformat(body["date"]) if body.get("date") else c.today
    loans = c.loans()
    lines, fx, base = (_merged(c, day, body.get("lines")) if body.get("merge")
                          else (body.get("lines"), rates(c.data, c.offline), None))
    needs_source = lines is None or any(ln.get("price") is None for ln in lines)
    source = price_source(c.data, c.offline) if needs_source else None
    snap = capture(c.group, day, source, fx, lines=lines, liabilities=_frozen_liabilities(c, body, base, loans))
    if body.get("merge"):
        snap = one_price(snap, body["lines"])
    return _saved(c, snap, base, loans)


def _saved(c: Ctx, snap: Snapshot, base: Snapshot | None, loans: list) -> dict:
    """The snapshot written, the other apps told, and what the caller shows of it."""
    snap.prices()   # an instrument at two prices is refused before the file is written: the pages could not read it
    path = save_snapshot(c.data, snap)
    if load_mode(c.data) == "delegated":
        _tell_etl(c.data, "delegated")  # sources.yaml may name new instruments since
    share(c.data, c.group)
    r = value(c.group, snap, c.root, loans)
    return {"date": snap.date.isoformat(), "file": path.relative_to(c.data).as_posix(), "lines": len(snap.lines),
            "merged_into": base.date.isoformat() if base else None,
            "net_worth_eur": round(r.net_worth_eur, 2), "note": NOTE}


def _import_read(c: Ctx) -> dict:
    """What a bank's or a broker's file would change in an account, for the owner to review. Nothing is written: what the
    owner keeps goes to ``snapshot-add``, as a line typed by hand does."""
    routes = _routes(c.data)
    codes = {k: r.symbol.split(".", 1)[1] for k, r in routes.securities.items() if r.venue == "euronext"}
    return {**preview(c.group, load_snapshots(c.data), codes, _body(c), c.today), "note": NOTE}


def _snapshot_refresh(c: Ctx) -> dict:
    """Today's snapshot: the latest one with the price of now for each instrument that has a source (``sources.yaml``), and
    today's rates. A price the owner typed for a line without a source stays, with its date. So does the last price of
    a source that is silent: it is named in ``kept``. Nothing is saved when no source answers."""
    if c.offline:
        raise ValueError("a refresh asks the price sources: it cannot be offline")
    base = base_snapshot(load_snapshots(c.data), c.today)
    if base is None:   # nothing frozen yet: the group's positions, priced now
        if not c.group.positions:
            raise ValueError("nothing to refresh: no line was entered yet")
        return {**_snapshot_add(Ctx(c.data, c.group, c.root, c.today)), "refreshed": [], "kept": []}
    fx = rates(c.data, offline=False).before(frozen(base.fx, base.fx_from, base.date))
    mapped = set(wanted(_routes(c.data))) & {ln.instrument for ln in base.lines}
    if not mapped and all(ln.currency == "EUR" for ln in base.lines):
        raise ValueError("nothing to refresh: no line has a price source (sources.yaml)")
    now, kept = prices_now(sorted(mapped), price_source(c.data, offline=False), fx, c.today)
    if mapped and not now:
        raise PriceUnavailable("nothing saved, no price source answers: " + "; ".join(
            f"{k['name']}: {k['reason']}" for k in kept))
    lines = [{**ln.model_dump(mode="json", exclude_none=True), **now.get(ln.instrument, {})} for ln in base.lines]
    loans = c.loans()
    snap = capture(c.group, c.today, None, fx, lines=lines, liabilities=list(base.liabilities))
    return {**_saved(c, snap, base, loans), "refreshed": sorted(now), "kept": kept}


def _line_row(ln, fx: Rates | None) -> dict:
    row = {"account_id": ln.account_id, "instrument": ln.instrument, "quantity": ln.quantity,
           "asset_class": ln.asset_class.value, "cost_basis": ln.cost_basis, "price": None, "currency": None, "price_source": None,
           "price_date": None, "value_eur": None}
    if fx is not None:
        row.update(price=ln.price, currency=ln.currency, price_source=ln.price_source,
                   price_date=ln.price_date.isoformat() if ln.price_date else None,
                   value_eur=round(fx.to_eur(ln.quantity * ln.price, ln.currency), 2))
    return row


def _accounts(c: Ctx) -> dict:
    """The group's entities and accounts, and each account's lines in the latest snapshot at their frozen prices,
    valued in EUR at 100 % (not weighted by ownership). Without a snapshot, the group's positions with no price:
    this verb never calls a price source, so the forms always have their accounts. The page reads it at each opening:
    the shares told to the other apps are brought up to date with it (a file edited by hand, an exchange just allowed)."""
    share(c.data, c.group)
    snaps = load_snapshots(c.data)
    names = {e.id: e.name for e in c.group.entities}
    if snaps:
        s = snaps[-1]
        fx, lines, meta = Rates(frozen(s.fx, s.fx_from, s.date)), s.lines, {"as_of": s.date.isoformat(), "from": "snapshot"}
    else:
        fx, lines, meta = None, c.group.positions, {"as_of": None, "from": "group.yaml"}
    rows = [_line_row(ln, fx) for ln in lines]
    accounts = []
    for a in c.group.accounts:
        mine = [r for r in rows if r["account_id"] == a.id]
        priced = fx is not None
        accounts.append({"id": a.id, "label": a.label, "kind": a.kind.value, "entity_id": a.entity_id,
                         "entity_name": names.get(a.entity_id, a.entity_id), "currency": a.currency,
                         "opened": a.opened.isoformat() if a.opened else None, "contributions": a.contributions,
                         "value_eur": round(sum(r["value_eur"] for r in mine), 2) if priced else None,
                         "lines": mine})
    entities = [{"id": e.id, "name": e.name, "kind": e.kind.value} for e in c.group.entities]
    return {**meta, "root_id": c.root, "entities": entities, "accounts": accounts,
            "asset_classes": [k.value for k in AssetClass], "note": NOTE}


def _tax(c: Ctx) -> dict:
    """The latent tax, as an order of magnitude: each rate, what it bears on and what was assumed (``patrimoine.tax``)."""
    t, _, _, as_of = latent_tax(c.data, c.group, c.root, c.offline, c.today)
    return {"as_of": as_of, "latent_gain_eur": round(t.latent_gain_eur, 2), "latent_tax_eur": round(t.latent_tax_eur, 2),
            "after_tax_net_worth_eur": round(t.after_tax_net_worth_eur, 2), "lines": [line_json(x) for x in t.lines],
            "unknown_cost_basis": t.unknown_cost_basis, "note": NOTE}


def _no_accounts() -> dict:
    """The accounts view of a data folder where nothing was entered yet: ``from`` null, the page's cue to start."""
    return {"as_of": None, "from": None, "root_id": None, "entities": [], "accounts": [],
            "asset_classes": [k.value for k in AssetClass], "note": NOTE}


def _income_add(c: Ctx) -> dict:
    return {**add_income(c.data, c.group, _body(c)), "note": NOTE}


def _goal_set(c: Ctx) -> dict:
    return {**set_goal(c.data, _body(c)), "note": NOTE}


def _loan_set(c: Ctx) -> dict:
    return {**set_loan(c.data, c.group, _body(c)), "note": NOTE}


def _routes(data: Path) -> SourceRoutes:
    path = data / "sources.yaml"
    return load_sources(path) if path.exists() else SourceRoutes(securities={}, crypto={})


def _tell_etl(data: Path, mode: str) -> bool:
    """What to collect, written for the ETL; False when the common folder is not there or refuses it: Patrimoine
    then prices by itself, so nothing else fails."""
    root = common_root()
    if root is None:
        return False
    try:
        write_wants(root, _routes(data) if mode == "delegated" else SourceRoutes(securities={}, crypto={}))
    except OSError:
        return False
    return True


def _collect(c: Ctx) -> dict:
    """Who collects the prices, what the ETL's file holds of them, and each instrument's source. Calls no price source."""
    mode = load_mode(c.data)
    return {**status(mode, _routes(c.data), read_feed(common_root()) if mode == "delegated" else None),
            "instruments": _instruments(c), "note": NOTE}


def _instruments(c: Ctx) -> list[dict]:
    """What may have a price source: the lines held, less the cash and the property, and whatever has one already."""
    snaps = load_snapshots(c.data)
    lines = snaps[-1].lines if snaps else c.group.positions
    refs = wanted(_routes(c.data))
    held = {ln.instrument: ln.asset_class for ln in lines}
    names = {k for k, kind in held.items() if kind not in (AssetClass.CASH, AssetClass.REAL_ESTATE)} | set(refs)
    return [{"name": k, "asset_class": held[k].value if k in held else None, "ref": refs[k][0] if k in refs else None}
            for k in sorted(names)]


def _source_set(c: Ctx) -> dict:
    """An instrument's source written, then its price asked once, for the owner to see that it is the right one. It is kept
    without a price too (``reason`` says why): the source may only be silent for now."""
    body = _body(c)
    name = body.get("instrument")
    ref = set_route(c.data, {i["name"] for i in _instruments(c)}, body)
    if load_mode(c.data) == "delegated":
        _tell_etl(c.data, "delegated")
    out = {"instrument": name, "ref": ref, "price": None, "currency": None, "price_source": None, "price_date": None,
           "reason": None, "note": NOTE}
    if ref is None:
        return out
    if c.offline:
        return {**out, "reason": "offline: not asked"}
    now, lacking = prices_now([name], price_source(c.data, offline=False, only=name), rates(c.data, offline=False), c.today)
    return {**out, **now[name]} if now else {**out, "reason": lacking[0]["reason"]}


def _collect_set(c: Ctx) -> dict:
    """The setting written, and what to collect told to the ETL (nothing left to collect once it is ``own``)."""
    told = _tell_etl(c.data, set_mode(c.data, _body(c)))
    return {**_collect(c), "told": told}


DEFI_NOTE = ("Positions lues à la demande, hors du Bilan. Lire montre tes adresses publiques et ton adresse IP aux serveurs "
             "interrogés. Récompenses non comptées. Calcul indicatif : pas un conseil, aucun ordre.")


def _defi(c: Ctx) -> dict:
    """The settings and the last reading kept. Asks nobody."""
    return {**defi_reading.settings(defi_config.load(c.data)), "reading": defi_reading.last(c.data), "note": DEFI_NOTE}


def _defi_set(c: Ctx) -> dict:
    """The settings changed. What was read of a wallet is not kept once one is removed."""
    body = _body(c)
    defi_config.change(c.data, body)
    if "remove" in body:
        defi_reading.forget(c.data)
    return _defi(c)


def _defi_read(c: Ctx) -> dict:
    """The positions read now: the one verb that sends the wallets' public addresses, and only when it is called."""
    if c.offline:
        raise ValueError("reading DeFi positions asks public nodes: it cannot be offline")
    defi_reading.read(c.data, rates(c.data, offline=False))
    return _defi(c)


HANDLERS = {"summary": _summary, "history": _history, "allocation": _allocation, "exposure": _exposure, "loans": _loans,
            "income": _income, "goals": _goals, "accounts": _accounts, "collect": _collect, "tax": _tax, "personal": _personal,
            "crypto-sales": _crypto_sales, "defi": _defi,
            "import-read": _import_read, "snapshot-add": _snapshot_add, "snapshot-refresh": _snapshot_refresh,
            "account-add": lambda c: {**add_account(c.data, _body(c)), "note": NOTE},
            "account-set": lambda c: {**set_account(c.data, _body(c), c.today), "note": NOTE},
            "income-add": _income_add, "goal-set": _goal_set, "loan-set": _loan_set, "collect-set": _collect_set,
            "source-set": _source_set, "defi-set": _defi_set, "defi-read": _defi_read,
            "personal-set": lambda c: {**set_personal(c.data, _body(c), c.today), "note": NOTE},
            "crypto-add": lambda c: {**add_crypto_operation(c.data, c.group, c.root, _body(c), c.today), "note": NOTE},
            "crypto-remove": lambda c: {**remove_crypto_operation(c.data, _body(c)), "note": NOTE},
            "income-remove": lambda c: {**remove_income(c.data, _body(c)), "note": NOTE},
            "goal-remove": lambda c: {**remove_goal(c.data, _body(c)), "note": NOTE},
            "loan-remove": lambda c: {**remove_loan(c.data, _body(c)), "note": NOTE}}
WRITES = ("import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove",
          "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read")
NO_GROUP = ("defi", "defi-set", "defi-read")   # they read no account: they work before any is entered
VERBS = tuple(HANDLERS)


def api_error(e: Exception) -> str:
    """An engine failure on one line, as the app shows it: a validation error's fields and messages, else the
    exception's own text (a missing file: its name)."""
    if isinstance(e, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'body'}: {err['msg']}" for err in e.errors())
    if isinstance(e, FileNotFoundError):
        return f"missing file {e.filename}"
    text = " ".join(str(e).split())
    return text or type(e).__name__


def run(verb: str, data: Path, root: str | None = None, offline: bool = False, today: dt.date | None = None,
        stdin: IO[str] | None = None, schedule: bool = False) -> dict:
    """The JSON document of ``verb``."""
    if verb not in HANDLERS:
        raise ValueError(f"unknown verb {verb!r}: one of {', '.join(VERBS)}")
    if verb == "accounts" and is_fresh(data):
        return {"verb": verb, **_no_accounts()}
    if verb in NO_GROUP or (verb == "account-add" and is_fresh(data)):   # account-add then makes the group
        group = Group(entities=[], ownerships=[], accounts=[], positions=[])
        root = ""
    else:
        group = load_group(data / "group.yaml")
        root = root or group.default_root()
    ctx = Ctx(data=data, group=group, root=root, today=today or dt.date.today(),
              offline=offline, stdin=stdin, schedule=schedule)
    return {"verb": verb, **HANDLERS[verb](ctx)}

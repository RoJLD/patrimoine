"""The engine's JSON verbs, which the app's server calls (spec-patrimoine-app-v1 §4, §6).

``patrimoine api <verb> [--data DIR] [--root ID] [--offline] [--at DATE]`` prints one JSON document on stdout;
``snapshot-add`` reads its JSON on stdin. Every figure is computed here, never in the app. Read only, except
``snapshot-add``, which writes one snapshot file in the data folder.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from .allocation import compute_drift
from .consolidate import ConsolidatedReport, consolidate
from .income import load_goals, load_income, monthly, progress
from .loader import load_fx, load_group, load_target
from .loans import load_loans
from .model import Group, Liability
from .snapshots import capture, history, load_snapshots, save_snapshot, value
from .valuation import ProvenanceSource


def _source(data: Path, offline: bool):
    # the CLI's source sweep (live routing, provenance), imported late to avoid a cycle
    from .cli import _build_source

    return _build_source(data, offline)


def _rates(data: Path) -> dict[str, float]:
    p = data / "fx.yaml"
    return load_fx(p).rates if p.exists() else {}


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
    """The latest snapshot at its frozen prices; without any, today's group.yaml positions priced now."""
    snaps = load_snapshots(data)
    loans = load_loans(data / "loans.yaml")
    if snaps:
        s = snaps[-1]
        prov = {ln.instrument: {"source": ln.price_source, "date": (ln.price_date or s.date).isoformat()}
                for ln in s.lines}
        return value(group, s, root, loans), {"as_of": s.date.isoformat(), "from": "snapshot", "provenance": prov}
    source = _source(data, offline)
    g = group
    if loans:
        listed = {x.id for x in group.liabilities}
        g = group.model_copy(update={"liabilities": list(group.liabilities)
                                     + [ln.as_liability(today) for ln in loans if ln.id not in listed]})
    report = consolidate(g, root, source, load_fx(data / "fx.yaml"))
    prov = ({k: {"source": v, "date": today.isoformat()} for k, v in source.provenance.items()}
            if isinstance(source, ProvenanceSource) else
            {p.instrument: {"source": "manuel", "date": today.isoformat()} for p in group.positions})
    return report, {"as_of": today.isoformat(), "from": "group.yaml", "provenance": prov}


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
    months = monthly(load_income(c.data / "income.yaml"), c.group, c.root, load_fx(c.data / "fx.yaml"))
    return {"root_id": c.root, "months": months, "note": NOTE}


def _goals(c: Ctx) -> dict:
    report, meta = c.latest()
    goals = [progress(g, report.net_worth_eur, c.today) for g in load_goals(c.data / "goals.yaml")]
    return {"as_of": meta["as_of"], "goals": goals,
            "note": "Arithmétique sur tes chiffres : pas une prévision, pas un conseil."}


def _snapshot_add(c: Ctx) -> dict:
    """One snapshot from stdin's JSON (``{date?, lines?, liabilities?}``), priced now where a line has none."""
    body = json.load(c.stdin) if c.stdin is not None else {}
    day = dt.date.fromisoformat(body["date"]) if body.get("date") else c.today
    lines = body.get("lines")
    needs_source = lines is None or any(ln.get("price") is None for ln in lines)
    source = _source(c.data, c.offline) if needs_source else None
    loans = c.loans()
    if "liabilities" in body:   # the owner's own list, frozen as given ([] for none)
        liabilities = [Liability.model_validate(x) for x in body["liabilities"] or []]
    else:   # the group's current ones; a loan's own principal left is added at valuation, never frozen here
        liabilities = [x for x in c.group.liabilities if x.id not in {ln.id for ln in loans}]
    snap = capture(c.group, day, source, _rates(c.data), lines=lines, liabilities=liabilities)
    path = save_snapshot(c.data, snap)
    r = value(c.group, snap, c.root, loans)
    return {"date": day.isoformat(), "file": path.relative_to(c.data).as_posix(), "lines": len(snap.lines),
            "net_worth_eur": round(r.net_worth_eur, 2), "note": NOTE}


HANDLERS = {"summary": _summary, "history": _history, "allocation": _allocation, "loans": _loans,
            "income": _income, "goals": _goals, "snapshot-add": _snapshot_add}
VERBS = tuple(HANDLERS)


def run(verb: str, data: Path, root: str | None = None, offline: bool = False, today: dt.date | None = None,
        stdin: IO[str] | None = None, schedule: bool = False) -> dict:
    """The JSON document of ``verb``."""
    if verb not in HANDLERS:
        raise ValueError(f"unknown verb {verb!r}: one of {', '.join(VERBS)}")
    group = load_group(data / "group.yaml")
    ctx = Ctx(data=data, group=group, root=root or group.default_root(), today=today or dt.date.today(),
              offline=offline, stdin=stdin, schedule=schedule)
    return {"verb": verb, **HANDLERS[verb](ctx)}

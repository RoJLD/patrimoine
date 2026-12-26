"""Dated snapshots with frozen prices, and the net worth's history (spec-patrimoine-app-v1 §2, §3, §6).

A snapshot (format ``snapshot`` v1, ``snapshots/<date>.yaml``) holds every line as the owner held it on that date,
with the price, currency, source and price date used then, and the FX rates of that day. The history values each
snapshot with its own frozen prices: it never moves when today's prices do. The group's structure (entities,
ownerships, accounts) is today's ``group.yaml``; a loan's principal left at the snapshot's date is added as a
liability unless the snapshot lists one of the same id.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .consolidate import ConsolidatedReport, consolidate
from .datahome import write_atomic
from .formats import KNOWN, check_version
from .loans import Loan
from .model import AssetClass, Group, Liability, Position
from .valuation import (
    DictPriceSource,
    FxConverter,
    Money,
    PriceSource,
    PriceUnavailable,
    ProvenanceSource,
    StaticFx,
)

FOLDER = "snapshots"


class SnapshotLine(BaseModel):
    model_config = ConfigDict(extra="allow")

    account_id: str
    instrument: str
    quantity: float
    asset_class: AssetClass
    cost_basis: float | None = None
    price: float
    currency: str = "EUR"
    price_source: str = "manuel"
    price_date: dt.date | None = None
    isin: str | None = None   # the title's own code, when a statement gave it: the next one finds the line by it


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="allow")

    v: int = KNOWN["snapshot"]
    date: dt.date
    fx: dict[str, float] = Field(default_factory=dict)
    fx_from: dict[str, dict] = Field(default_factory=dict)   # who gave each rate, and its day: {source, date?}
    lines: list[SnapshotLine] = Field(default_factory=list)
    liabilities: list[Liability] = Field(default_factory=list)

    @field_validator("v")
    @classmethod
    def _known(cls, v: int) -> int:
        check_version({"v": v}, "snapshot")
        return v

    def prices(self) -> DictPriceSource:
        out: dict[str, Money] = {}
        for ln in self.lines:
            m = Money(ln.price, ln.currency)
            if out.setdefault(ln.instrument, m) != m:
                raise ValueError(f"snapshot {self.date}: {ln.instrument} has two prices")
        return DictPriceSource(out)


def path_of(data: Path, day: dt.date) -> Path:
    return data / FOLDER / f"{day.isoformat()}.yaml"


def load_snapshot(path: str | Path) -> Snapshot:
    p = Path(path)
    raw = check_version(yaml.safe_load(p.read_text(encoding="utf-8")) or {}, "snapshot", str(p))
    return Snapshot.model_validate(raw)


def load_snapshots(data: str | Path) -> list[Snapshot]:
    """Every snapshot of ``data/snapshots``, oldest first."""
    folder = Path(data) / FOLDER
    if not folder.is_dir():
        return []
    return sorted((load_snapshot(f) for f in folder.glob("*.yaml")), key=lambda s: s.date)


def save_snapshot(data: str | Path, snap: Snapshot) -> Path:
    """Write ``snap`` as ``snapshots/<date>.yaml`` (atomic). A file there of a newer format is refused, never
    overwritten; one of this format is replaced (a snapshot is retaken for its date)."""
    p = path_of(Path(data), snap.date)
    if p.exists():
        check_version(yaml.safe_load(p.read_text(encoding="utf-8")) or {}, "snapshot", str(p))
    body = snap.model_dump(mode="json", exclude_none=True)
    body["v"] = KNOWN["snapshot"]
    if not snap.fx_from:
        del body["fx_from"]
    write_atomic(p, yaml.safe_dump(body, sort_keys=False, allow_unicode=True))
    return p


def _line(ln: dict, day: dt.date, source: PriceSource | None, accounts: set[str]) -> SnapshotLine:
    """One snapshot line: the owner's price when given (``manuel`` unless named), else the source's now."""
    pos = Position.model_validate({k: ln[k] for k in ln if k in Position.model_fields})
    if pos.account_id not in accounts:
        raise ValueError(f"line {pos.instrument}: unknown account {pos.account_id!r}")
    if ln.get("price") is not None:
        pday = dt.date.fromisoformat(str(ln["price_date"])) if ln.get("price_date") else day
        return SnapshotLine(**pos.model_dump(), price=float(ln["price"]), currency=ln.get("currency", "EUR"),
                            price_source=ln.get("price_source", "manuel"), price_date=pday, isin=ln.get("isin"))
    m = source.unit_price(pos.instrument)
    src = source.provenance.get(pos.instrument, "manuel") if isinstance(source, ProvenanceSource) else "manuel"
    of = source.dates.get(pos.instrument, day) if isinstance(source, ProvenanceSource) else day
    return SnapshotLine(**pos.model_dump(), price=m.amount, currency=m.currency, price_source=src, price_date=of,
                        isin=ln.get("isin"))


def capture(group: Group, day: dt.date, source: PriceSource | None, rates: Mapping[str, float],
            lines: list[dict] | None = None, liabilities: list[Liability] | None = None) -> Snapshot:
    """A snapshot for ``day``: ``lines`` (dicts: a position, and a ``price`` with its ``currency`` when the owner gives
    it) or else the group's current positions; a line without a price is priced by ``source`` now, its source named
    from the provenance when ``source`` keeps one. Every line has its price or nothing is frozen: a total short of a line
    would stay in the history for good. The refusal names all the lines without one.
    ``liabilities`` is what the snapshot freezes (``[]`` for none); without it, the group's current ones."""
    raw = lines if lines is not None else [p.model_dump(mode="json") for p in group.positions]
    accounts = {a.id for a in group.accounts}
    out, lacking = [], {}
    for ln in raw:
        try:
            out.append(_line(ln, day, source, accounts))
        except (KeyError, PriceUnavailable) as e:
            lacking[ln["instrument"]] = str(e.args[0] if e.args else e)
    if lacking:
        raise PriceUnavailable("nothing saved, a price is missing (give it, or try again later): " + "; ".join(
            f"{name}: {why}" for name, why in lacking.items()))
    used = {ln.currency for ln in out if ln.currency != "EUR"}
    missing = sorted(c for c in used if c not in rates)
    if missing:
        raise KeyError(f"no FX rate for {', '.join(missing)} on {day}")
    fx = {c: float(rates[c]) for c in sorted(used)}
    said = {c: {k: v for k, v in of.items() if k != "rate" and v is not None}
            for c, of in sorted(getattr(rates, "used", {}).items()) if c in fx}
    frozen = list(group.liabilities) if liabilities is None else list(liabilities)
    return Snapshot(date=day, fx=fx, fx_from=said, lines=out, liabilities=frozen)


def one_price(snap: Snapshot, given: list[dict]) -> Snapshot:
    """``snap`` with one price for each instrument of ``given``, as its valuation needs: held in several accounts, it takes
    the latest of its prices in all of them, the given one on the same day. No quantity moves."""
    keys = {(str(ln["account_id"]), str(ln["instrument"])) for ln in given}
    best: dict[str, SnapshotLine] = {}
    for ln in sorted(snap.lines, key=lambda x: (x.price_date or dt.date.min, (x.account_id, x.instrument) in keys)):
        best[ln.instrument] = ln
    named = {name for _, name in keys}
    same = ("price", "currency", "price_source", "price_date")

    def aligned(ln: SnapshotLine) -> SnapshotLine:
        last = best[ln.instrument]
        if ln.instrument not in named or (ln.price, ln.currency) == (last.price, last.currency):
            return ln   # two balances in euros each keep their own source and day
        return ln.model_copy(update={k: getattr(last, k) for k in same})

    lines = [aligned(ln) for ln in snap.lines]
    return snap.model_copy(update={"lines": lines})


def group_at(group: Group, snap: Snapshot, loans: list[Loan] = ()) -> Group:
    """The group as it stood at the snapshot: its lines as positions, its liabilities plus each loan's principal
    left at that date (a liability the snapshot lists by the same id wins)."""
    listed = {x.id for x in snap.liabilities}
    liabilities = list(snap.liabilities) + [ln.as_liability(snap.date) for ln in loans if ln.id not in listed]
    positions = [Position.model_validate(ln.model_dump(include=set(Position.model_fields))) for ln in snap.lines]
    return Group(entities=group.entities, ownerships=group.ownerships, accounts=group.accounts,
                 positions=positions, liabilities=[x for x in liabilities if x.amount > 0.0])


def value(group: Group, snap: Snapshot, root: str, loans: list[Loan] = (),
          fx: FxConverter | None = None) -> ConsolidatedReport:
    """The consolidated report of ``snap`` at its own frozen prices and FX."""
    return consolidate(group_at(group, snap, loans), root, snap.prices(), fx or StaticFx(snap.fx))


def history(group: Group, snaps: list[Snapshot], root: str, loans: list[Loan] = ()) -> list[dict]:
    """One point per snapshot, oldest first: its date, net worth, gross assets and liabilities in EUR."""
    out = []
    for s in sorted(snaps, key=lambda s: s.date):
        r = value(group, s, root, loans)
        out.append({"date": s.date.isoformat(), "net_worth_eur": round(r.net_worth_eur, 2),
                    "gross_assets_eur": round(r.gross_assets_eur, 2), "liabilities_eur": round(r.liabilities_eur, 2)})
    return out

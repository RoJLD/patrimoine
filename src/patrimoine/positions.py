"""What is held in shares, told to the owner's other apps (wi-patrimoine-vcc-source): Patrimoine is the one source of the
positions as soon as it is there.

The file is ``patrimoine/shared/personal/patrimoine/positions.json`` in the folder the owner's apps share, the hub
kit's feed format 1 (docs/formats.md). It stays on this computer, readable by its owner alone, and holds the shares of
the securities accounts and nothing else: no account name, no owner, no value. A second file beside it, ``avoirs.json``
(wi-patrimoine-avoirs-feed), holds the crypto-assets and the cash waiting in the securities accounts, never a bank's
balance. Each file is an exchange of its own, written only while the owner allows it (``links``, asked before each
write); without a yes nothing is written, and Patrimoine works the same.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .collect import wanted
from .datahome import data_home, write_atomic
from .links import linked_root
from .loader import SourceRoutes, load_sources
from .model import AccountKind, AssetClass, Group
from .snapshots import Snapshot, load_snapshots
from .valuation import StaticFx

TOPIC = "patrimoine/positions"
FILE = Path("patrimoine") / "shared" / "personal" / f"{TOPIC}.json"
HOLDINGS_TOPIC = "patrimoine/avoirs"
HOLDINGS_FILE = Path("patrimoine") / "shared" / "personal" / f"{HOLDINGS_TOPIC}.json"
READER = "valeur-contre-cours"
VERSION = 1
KINDS = (AccountKind.CTO, AccountKind.PEA)


def share_lines(data: Path, group: Group) -> list[dict]:
    """One record per share and account: the latest snapshot's lines, else the group's positions. ``cost_basis`` is what
    the whole line cost, in euros (as ``tax`` reads it): a share's cost is that over the quantity."""
    snaps = load_snapshots(data)
    lines = snaps[-1].lines if snaps else group.positions
    kinds = {a.id: a.kind for a in group.accounts}
    sources = data / "sources.yaml"
    refs = wanted(load_sources(sources) if sources.exists() else SourceRoutes(securities={}, crypto={}))
    out = []
    for ln in lines:
        kind = kinds.get(ln.account_id)
        if kind not in KINDS or ln.asset_class is not AssetClass.EQUITY or ln.quantity <= 0:
            continue
        record = {"instrument": ln.instrument, "account_kind": kind.value, "quantity": ln.quantity}
        if ln.instrument in refs:
            record["ref"] = refs[ln.instrument][0]
        if ln.cost_basis is not None and ln.cost_basis > 0:
            record.update(unit_cost=round(ln.cost_basis / ln.quantity, 6), currency="EUR")
        out.append(record)
    return out


def _holding(kind: AccountKind | None, asset_class: AssetClass) -> str | None:
    """Which part of ``avoirs`` a line belongs to. The stablecoins are crypto-assets there, and the cash of a
    crypto wallet is part of the wallet."""
    if asset_class in (AssetClass.CRYPTO, AssetClass.STABLECOIN) or (kind is AccountKind.CRYPTO_WALLET and asset_class is AssetClass.CASH):
        return "crypto"
    return "cash" if kind in KINDS and asset_class is AssetClass.CASH else None


def _crypto_records(lines: list, fx: StaticFx) -> list[dict]:
    """One record per instrument, all wallets together: its quantity, its frozen price in euros, and what one cost when
    every line says it."""
    held: dict[str, list] = {}
    for ln in lines:
        if ln.quantity > 0:
            held.setdefault(ln.instrument, []).append(ln)
    out = []
    for instrument, same in held.items():
        quantity = sum(ln.quantity for ln in same)
        record = {"kind": "crypto", "instrument": instrument, "quantity": quantity, "currency": "EUR",
                  "price": round(fx.to_eur(same[0].price, same[0].currency), 8)}
        if same[0].price_date is not None:
            record["price_date"] = same[0].price_date.isoformat()
        costs = [ln.cost_basis for ln in same]
        if all(c is not None and c > 0 for c in costs):
            record["unit_cost"] = round(sum(costs) / quantity, 8)
        out.append(record)
    return out


def holdings(snaps: list[Snapshot], group: Group) -> tuple[list[str], list[dict]]:
    """What ``avoirs`` says of the latest snapshot: the parts Patrimoine covers, and their records. A part is covered once
    a line of it was ever entered: the other apps then take an empty part for « nothing is held », and keep their own
    figures for a part never entered here. A currency without its rate is a ``KeyError``: no half-told file."""
    kinds = {a.id: a.kind for a in group.accounts}
    parts = {_holding(kinds.get(ln.account_id), ln.asset_class) for s in snaps for ln in s.lines} - {None}
    if not parts:
        return [], []
    last, fx = snaps[-1], StaticFx(snaps[-1].fx)
    lines = {p: [ln for ln in last.lines if _holding(kinds.get(ln.account_id), ln.asset_class) == p] for p in parts}
    cash: dict[str, float] = {}
    for ln in lines.get("cash", []):
        kind = kinds[ln.account_id].value
        cash[kind] = cash.get(kind, 0.0) + fx.to_eur(ln.price, ln.currency) * ln.quantity
    records = [{"kind": "cash", "account_kind": k, "amount": round(v, 2), "currency": "EUR"} for k, v in cash.items()]
    return sorted(parts), records + _crypto_records(lines.get("crypto", []), fx)


def _told(path: Path, said: dict) -> bool:
    """Whether the file already says it, its time aside."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return all(raw.get(k) == v for k, v in said.items())
    except (OSError, ValueError, AttributeError):
        return False


def _tell(path: Path, topic: str, said: dict, now: dt.datetime | None) -> None:
    if _told(path, said):
        return
    now = now or dt.datetime.now(dt.UTC)
    body = {"v": VERSION, "topic": topic, "owner": "patrimoine", "usage": "personal",
            "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), **said}
    write_atomic(path, json.dumps(body, ensure_ascii=False) + "\n", private=True)


def _share_holdings(root: Path, data: Path, group: Group, now: dt.datetime | None) -> None:
    try:
        covers, records = holdings(load_snapshots(data), group)
    except KeyError:   # a rate is missing: the last file stays
        return
    if covers:
        _tell(root / HOLDINGS_FILE, HOLDINGS_TOPIC, {"covers": covers, "records": records}, now)


def _allowed(topic: str) -> Path | None:
    """The folder the exchange goes through, while the owner allows it. A disk not mounted: nothing is made in its place."""
    root = linked_root("patrimoine", READER, topic)
    return root if root is not None and root.is_dir() else None


def _share_positions(root: Path, data: Path, group: Group, now: dt.datetime | None) -> bool:
    records, path = share_lines(data, group), root / FILE
    if not records and not path.exists():
        return False
    _tell(path, TOPIC, {"records": records}, now)
    return True


def share(data: Path, group: Group, now: dt.datetime | None = None) -> bool:
    """Write the files the owner allows when what is held changed; True when the shares' one is up to date. That one is
    never made for a first empty list (the other apps would take it for « nothing is held »), but emptied once every share
    is sold. Only the owner's own data home is told: a folder tried with ``--data`` never replaces it. A folder that
    refuses fails nothing else."""
    if data.resolve() != data_home().resolve():
        return False
    try:
        holdings_root, positions_root = _allowed(HOLDINGS_TOPIC), _allowed(TOPIC)
        if holdings_root is not None:
            _share_holdings(holdings_root, data, group, now)
        return positions_root is not None and _share_positions(positions_root, data, group, now)
    except (OSError, ValueError):
        return False

"""What is held in shares, told to the owner's other apps (wi-patrimoine-vcc-source): Patrimoine is the one source of the
positions as soon as it is there.

The file is ``patrimoine/shared/personal/patrimoine/positions.json`` in the common folder ``HUB_DATA`` names, the hub
kit's feed format 1 (docs/formats.md). It stays on this computer, readable by its owner alone, and holds the shares of
the securities accounts and nothing else: no account name, no owner, no value. Without that folder nothing is written,
and Patrimoine works the same.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .collect import common_root, wanted
from .datahome import data_home, write_atomic
from .loader import SourceRoutes, load_sources
from .model import AccountKind, AssetClass, Group
from .snapshots import load_snapshots

TOPIC = "patrimoine/positions"
FILE = Path("patrimoine") / "shared" / "personal" / f"{TOPIC}.json"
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


def _records_in(path: Path) -> list | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))["records"]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def share(data: Path, group: Group, now: dt.datetime | None = None) -> bool:
    """Write the file when what is held changed; True when it is up to date. Never made for a first empty list (the
    other apps would take it for « nothing is held »), but emptied once every share is sold. Only the owner's own data
    home is told: a folder tried with ``--data`` never replaces it. A folder that refuses fails nothing else."""
    if data.resolve() != data_home().resolve():
        return False
    records = share_lines(data, group)
    try:
        root = common_root()
        if root is None or not root.is_dir():   # a disk not mounted: nothing is made in its place
            return False
        path = root / FILE
        if not records and not path.exists():
            return False
        if _records_in(path) != records:
            now = now or dt.datetime.now(dt.UTC)
            body = {"v": VERSION, "topic": TOPIC, "owner": "patrimoine", "usage": "personal",
                    "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "records": records}
            write_atomic(path, json.dumps(body, ensure_ascii=False) + "\n", private=True)
    except (OSError, ValueError):
        return False
    return True

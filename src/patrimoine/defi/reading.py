"""One reading: every wallet, on each of its chains, when the owner asks for it and never by itself. The last one is kept in
the data home's ``cache/defi.json``, so that showing it again asks nobody."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from ..datahome import write_atomic
from ..valuation import FxConverter
from . import aave
from .config import DefiConfig, load
from .rpc import CHAINS, Node, NodeError, Post

CACHE = Path("cache") / "defi.json"
VERSION = 1


def _rows(lines: list[aave.Line], fx: FxConverter) -> list[dict]:
    return [{"symbol": x.symbol, "asset": x.asset, "amount": x.amount, "value_eur": round(fx.to_eur(x.usd, "USD"), 2),
             "yearly_rate": round(x.rate, 6), "collateral": x.collateral} for x in sorted(lines, key=lambda x: -x.usd)]


def _position(wallet, chain: str, node: Node, a: aave.Account, fx: FxConverter) -> dict:
    supplied, borrowed = (fx.to_eur(sum(x.usd for x in side), "USD") for side in (a.supplied, a.borrowed))
    fall = a.fall_to_liquidation
    return {"wallet": wallet.name, "address": wallet.address, "chain": chain, "protocol": aave.NAME, "block": node.block,
            "as_of": dt.datetime.fromtimestamp(node.timestamp, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "supplied": _rows(a.supplied, fx), "borrowed": _rows(a.borrowed, fx),
            "supplied_eur": round(supplied, 2), "borrowed_eur": round(borrowed, 2), "net_eur": round(supplied - borrowed, 2),
            "health_factor": None if a.health_factor is None else round(a.health_factor, 4),
            "fall_to_liquidation": None if fall is None else round(fall, 4)}


def read(data: Path, fx: FxConverter, send: Post | None = None) -> dict:
    """Asks the nodes and keeps the answer. A chain that fails is named in ``faults`` and the reading is not
    ``complete``; when all fail, nothing is kept and the former reading stays."""
    cfg = load(data)
    if not cfg.enabled:
        raise ValueError("reading DeFi positions is off: it shows your public addresses to the nodes it asks (defi-set)")
    if not cfg.wallets:
        raise ValueError("no wallet to read: add a public address first (defi-set)")
    fx.to_eur(1.0, "USD")   # no rate, no reading: said before any address is sent
    positions, faults, answered = [], [], 0
    nodes: dict[str, Node] = {}
    for w in cfg.wallets:
        for chain in w.chains:
            try:
                node = nodes.get(chain) or nodes.setdefault(chain, Node(chain, cfg.url(chain), send))
                account = aave.read(node, chain, w.address)
            except NodeError as e:
                faults.append({"wallet": w.name, "chain": chain, "reason": str(e)})
                continue
            answered += 1
            if account is not None:
                positions.append(_position(w, chain, node, account, fx))
    if not answered:
        raise ValueError("nothing read: " + "; ".join(f"{CHAINS[f['chain']].label}: {f['reason']}" for f in faults))
    out = {"v": VERSION, "positions": positions, "faults": faults, "complete": not faults,
           "net_eur": round(sum(p["net_eur"] for p in positions), 2)}
    write_atomic(data / CACHE, json.dumps(out, ensure_ascii=False), private=True)
    return out


def last(data: Path) -> dict | None:
    """The reading kept, or None: none yet, another version's, or not readable."""
    try:
        out = json.loads((data / CACHE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return out if isinstance(out, dict) and out.get("v") == VERSION else None


def forget(data: Path) -> None:
    (data / CACHE).unlink(missing_ok=True)


def settings(cfg: DefiConfig) -> dict:
    """What the page shows of the settings; of the owner's own node, only that there is one (its URL may hold a key)."""
    return {"enabled": cfg.enabled, "wallets": [{"name": w.name, "address": w.address, "chains": w.chains} for w in cfg.wallets],
            "own_nodes": sorted(cfg.rpc), "chains": [{"id": k, "label": c.label} for k, c in CHAINS.items()],
            "protocols": [aave.NAME]}

"""One reading: every wallet, on each of its chains, when the owner asks for it and never by itself. The last one is kept in
the data home's ``cache/defi.json``, so that showing it again asks nobody."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from ..datahome import write_atomic
from ..valuation import FxConverter
from . import aave, morpho
from .config import PROTOCOLS, DefiConfig, Wallet, load
from .position import Account, Line, total_usd
from .rpc import CHAINS, Node, NodeError, Post, get

CACHE = Path("cache") / "defi.json"
VERSION = 1


def _eur(usd: float | None, fx: FxConverter) -> float | None:
    return None if usd is None else round(fx.to_eur(usd, "USD"), 2)


def _rows(lines: list[Line], fx: FxConverter) -> list[dict]:
    return [{"symbol": x.symbol, "asset": x.asset, "amount": x.amount, "value_eur": _eur(x.usd, fx),
             "yearly_rate": None if x.rate is None else round(x.rate, 6), "rate_basis": x.basis, "collateral": x.collateral}
            for x in sorted(lines, key=lambda x: -(x.usd or 0))]


def _position(wallet: Wallet, chain: str, node: Node, a: Account, fx: FxConverter) -> dict:
    supplied, borrowed = total_usd(a.supplied), total_usd(a.borrowed)
    net = None if supplied is None or borrowed is None else supplied - borrowed
    fall = a.fall_to_liquidation
    return {"wallet": wallet.name, "address": wallet.address, "chain": chain, "protocol": a.protocol, "market": a.market,
            "block": node.block, "as_of": dt.datetime.fromtimestamp(node.timestamp, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "supplied": _rows(a.supplied, fx), "borrowed": _rows(a.borrowed, fx),
            "supplied_eur": _eur(supplied, fx), "borrowed_eur": _eur(borrowed, fx), "net_eur": _eur(net, fx),
            "health_factor": None if a.health_factor is None else round(a.health_factor, 4),
            "fall_to_liquidation": None if fall is None else round(fall, 4)}


class _Reading:
    """The positions found, what failed and how many questions were answered, wallet after wallet."""

    def __init__(self, cfg: DefiConfig, fx: FxConverter, send: Post | None, ask: morpho.Get) -> None:
        self.cfg, self.fx, self.send, self.ask = cfg, fx, send, ask
        self.positions: list[dict] = []
        self.faults: list[dict] = []
        self.answered = 0
        self.nodes: dict[str, Node] = {}

    def _fault(self, w: Wallet, chain: str | None, protocol: str | None, reason: object) -> None:
        self.faults.append({"wallet": w.name, "chain": chain, "protocol": protocol, "reason": str(reason)})

    def wallet(self, w: Wallet) -> None:
        where = None
        if morpho.NAME in self.cfg.protocols:
            try:
                where = morpho.places(self.ask, w.address, w.chains)
            except NodeError as e:
                self._fault(w, None, morpho.NAME, e)
        for chain in w.chains:
            if aave.NAME not in self.cfg.protocols and where is None:
                continue    # nothing to ask this chain
            try:
                node = self.nodes.get(chain) or self.nodes.setdefault(chain, Node(chain, self.cfg.url(chain), self.send))
            except NodeError as e:
                self._fault(w, chain, None, e)
                continue
            if aave.NAME in self.cfg.protocols:
                self._aave(w, chain, node)
            if where is not None:
                self._morpho(w, chain, node, where[chain])

    def _keep(self, w: Wallet, chain: str, node: Node, accounts: list[Account]) -> None:
        self.answered += 1
        self.positions += [_position(w, chain, node, a, self.fx) for a in accounts]

    def _aave(self, w: Wallet, chain: str, node: Node) -> None:
        try:
            account = aave.read(node, chain, w.address)
        except NodeError as e:
            self._fault(w, chain, aave.NAME, e)
            return
        self._keep(w, chain, node, [account] if account else [])

    def _morpho(self, w: Wallet, chain: str, node: Node, where: morpho.Places) -> None:
        accounts, faults = morpho.read(node, chain, w.address, where, self.ask)
        for reason in faults:
            self._fault(w, chain, morpho.NAME, reason)
        if accounts or not faults:
            self._keep(w, chain, node, accounts)


def _said(fault: dict) -> str:
    chain = CHAINS[fault["chain"]].label if fault["chain"] else None
    return f"{chain or fault['protocol']}: {fault['reason']}"


def read(data: Path, fx: FxConverter, send: Post | None = None, ask: morpho.Get = get) -> dict:
    """Asks, and keeps the answer. What fails is named in ``faults``, a position without a price counts for nothing in the
    total, and the reading is then not ``complete``; when all fail, nothing is kept and the former reading stays."""
    cfg = load(data)
    if not cfg.enabled:
        raise ValueError("reading DeFi positions is off: it shows your public addresses to those it asks (defi-set)")
    if not cfg.wallets:
        raise ValueError("no wallet to read: add a public address first (defi-set)")
    fx.to_eur(1.0, "USD")   # no rate, no reading: said before any address is sent
    got = _Reading(cfg, fx, send, ask)
    for w in cfg.wallets:
        got.wallet(w)
    if not got.answered:
        raise ValueError("nothing read: " + "; ".join(_said(f) for f in got.faults))
    nets = [p["net_eur"] for p in got.positions]
    out = {"v": VERSION, "read_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "positions": got.positions,
           "faults": got.faults, "complete": not got.faults and None not in nets,
           "net_eur": round(sum(n for n in nets if n is not None), 2)}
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
            "protocols": cfg.protocols, "known_protocols": list(PROTOCOLS)}

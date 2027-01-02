"""Morpho: the vaults an address has money in, and its lending markets, each with its own debt and its own liquidation.

Morpho's contracts do not list what an address holds, so Morpho's public API (``api.morpho.org``, no key) is asked which
markets and vaults; every amount, debt and price is then read from the contracts, like Aave's. The API gives one figure
more, what a vault earned over the last seven days, because no contract says it.

The contracts' addresses are those of Morpho's npm package ``@morpho-org/morpho-ts`` 4.12.0 and the paths those of its
documentation (docs.morpho.org/api), both read on 2027-01-02. Morpho has no price in dollars: the token lent is priced by
Aave's oracle on the same chain, and the collateral by the market's own oracle, the one that decides a liquidation.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from . import aave
from .position import SEVEN_DAYS, Account, Line
from .rpc import CHAINS, Node, NodeError, Words, address_word, word

NAME, VAULT = "morpho", "morpho-vault"
API = "https://api.morpho.org"
CONTRACTS = {
    "ethereum": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb",
    "base": "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb",
    "arbitrum": "0x6c247b1f6182318877311737bac0844baa518f5e",
    "optimism": "0xce95afbb8ea029495c66020883f87aae8864af92",
    "polygon": "0x1bf0c2541f820e775182832f06c0b7fc27a25f67",
}
# what the address is in: the path of the list, its identifier's name and its form
LISTS = {"markets": ("/v0/blue/users/{}/positions", "market_id", re.compile(r"0x[0-9a-f]{64}")),
         "v1": ("/v0/vaults-v1/users/{}/positions", "vault_address", re.compile(r"0x[0-9a-f]{40}")),
         "v2": ("/v0/vaults-v2/users/{}/positions", "vault_address", re.compile(r"0x[0-9a-f]{40}"))}
EARNED = {"v1": "/v0/vaults-v1/{}:{}/apy-averages?lookback=seven_days", "v2": "/v1/vaults-v2/{}:{}/apy-averages?lookback=seven_days"}
AT_MOST = 100    # the longest page of the API; an address in more places than that is refused, not cut short
MARKET_PARAMS, POSITION, MARKET, PRICE, BORROW_RATE = "2c3c9157", "93c52062", "5c60e39a", "a035b1fe", "8c00bf6b"
DECIMALS, SYMBOL, ASSET, BALANCE, TO_ASSETS = "313ce567", "95d89b41", "38d52e0f", "70a08231", "07a2d13a"
WAD, PRICE_SCALE, YEAR, NOBODY = 10**18, 10**36, 31_536_000, "0x" + "0" * 40
VIRTUAL_SHARES, VIRTUAL_ASSETS = 10**6, 1    # the contract adds them to each side of a share's price

Get = Callable[[str], bytes]


@dataclass
class Places:
    """Where an address is on one chain: the markets' identifiers, and each vault with its version."""

    markets: list[str] = field(default_factory=list)
    vaults: list[tuple[str, str]] = field(default_factory=list)


def _ask(get: Get, path: str) -> dict:
    try:
        doc = json.loads(get(API + path))
    except (ValueError, RecursionError):
        raise NodeError("Morpho's API did not answer in JSON") from None
    if not isinstance(doc, dict):
        raise NodeError("Morpho's API answered something else")
    return doc


def places(get: Get, address: str, chains: list[str]) -> dict[str, Places]:
    """Where ``address`` is, on each of ``chains``. One question for each list, whatever the number of chains."""
    out, ids = {c: Places() for c in chains}, {CHAINS[c].id: c for c in chains}
    wanted = f"?chain_ids={','.join(str(i) for i in ids)}&limit={AT_MOST}"
    for kind, (path, key, form) in LISTS.items():
        doc = _ask(get, path.format(address) + wanted)
        rows = doc.get("data")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise NodeError("Morpho's API gave no list")
        if doc.get("cursor"):
            raise NodeError(f"more than {AT_MOST} places in Morpho: too many to read")
        for row in rows:
            chain, one = ids.get(row.get("chain_id")), str(row.get(key)).lower()
            if chain is None or not form.fullmatch(one):
                raise NodeError("Morpho's API named a place that is not one")
            if kind == "markets":
                out[chain].markets.append(one)
            else:
                out[chain].vaults.append((kind, one))
    return out


# --- the tokens -----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Token:
    address: str
    symbol: str
    units: int


def _tokens(node: Node, addresses: list[str]) -> list[Token]:
    got = node.read([(a, s, b"") for a in addresses for s in (DECIMALS, SYMBOL)])
    out = []
    for i, a in enumerate(addresses):
        decimals = got[2 * i].uint(0)
        if decimals > 36:
            raise NodeError("Morpho: a token has impossible decimals")
        try:
            name = got[2 * i + 1].at(0).data().decode("utf-8", "replace")
        except NodeError:    # a few old tokens write their symbol another way
            name = ""
        name = "".join(c for c in name if c.isprintable())[:24]
        out.append(Token(a, name or f"{a[:6]}…{a[-4:]}", 10 ** decimals))
    return out


# --- a market -------------------------------------------------------------------------------------------------------------

def yearly(rate: float) -> float:
    """A rate by the second, compounded over a year."""
    if rate * YEAR > 7:      # more than 100 000 % a year
        raise NodeError("Morpho: a rate that cannot be")
    return math.expm1(rate * YEAR)


@dataclass(frozen=True)
class State:
    """A market's totals with the interest run since they were last written, as the contract will count it."""

    supply: int
    supply_shares: int
    borrow: int
    borrow_shares: int
    fee: int

    @classmethod
    def at(cls, now: int, m: Words, rate: int) -> State:
        supply, supply_shares, borrow, borrow_shares, since, fee = (m.uint(i) for i in range(6))
        x = rate * max(0, now - since)
        second = x * x // (2 * WAD)     # the contract's own expansion of e^x - 1, rounded as it does
        interest = borrow * (x + second + second * x // (3 * WAD)) // WAD
        supply, borrow, cut = supply + interest, borrow + interest, interest * fee // WAD
        supply_shares += cut * (supply_shares + VIRTUAL_SHARES) // (supply - cut + VIRTUAL_ASSETS)
        return cls(supply, supply_shares, borrow, borrow_shares, fee)

    def supplied(self, shares: int) -> int:
        return shares * (self.supply + VIRTUAL_ASSETS) // (self.supply_shares + VIRTUAL_SHARES)

    def owed(self, shares: int) -> int:
        return -(-shares * (self.borrow + VIRTUAL_ASSETS) // (self.borrow_shares + VIRTUAL_SHARES))   # rounded up

    def supply_rate(self, rate: int) -> float:
        used = self.borrow / self.supply if self.supply else 0.0
        return rate / WAD * used * (1 - self.fee / WAD)


def _market(node: Node, chain: str, user: bytes, market: str) -> Account | None:
    blue, key = CONTRACTS[chain], bytes.fromhex(market[2:])
    params, held, m = node.read([(blue, MARKET_PARAMS, key), (blue, POSITION, key + user), (blue, MARKET, key)])
    supply_shares, borrow_shares, pledged = (held.uint(i) for i in range(3))
    if not (supply_shares or borrow_shares or pledged):
        return None      # left since the API looked
    loan, collateral, oracle, model = (params.address(i) for i in range(4))
    args = b"".join(word(params.uint(i)) for i in range(5)) + b"".join(word(m.uint(i)) for i in range(6))
    rate = node.read([(model, BORROW_RATE, args)])[0].uint(0) if model != NOBODY else 0
    state, usd = State.at(node.timestamp, m, rate), aave.price(node, chain, loan)
    lent = _tokens(node, [loan])[0]

    def line(units: int, yearly_rate: float) -> Line:
        amount = units / lent.units
        return Line(lent.symbol, loan, amount, None if usd is None else amount * usd, yearly_rate)

    supplied = [line(state.supplied(supply_shares), yearly(state.supply_rate(rate)))] if supply_shares else []
    owed = state.owed(borrow_shares)
    borrowed = [line(owed, yearly(rate / WAD))] if borrow_shares else []
    if not pledged:
        return Account(NAME, supplied, borrowed, 0.0 if owed else None, lent.symbol)
    pledge = _tokens(node, [collateral])[0]
    worth = pledged * node.read([(oracle, PRICE, b"")])[0].uint(0) // PRICE_SCALE     # in the smallest unit of the token lent
    value = None if usd is None else worth / lent.units * usd
    supplied.append(Line(pledge.symbol, collateral, pledged / pledge.units, value, 0.0, collateral=True))
    return Account(NAME, supplied, borrowed, worth * params.uint(4) / WAD / owed if owed else None, f"{pledge.symbol} / {lent.symbol}")


# --- a vault --------------------------------------------------------------------------------------------------------------

def _earned(get: Get, kind: str, chain: str, vault: str) -> float | None:
    """What the vault earned over seven days, as a yearly rate; None when the API does not say: the position still counts."""
    try:
        doc = _ask(get, EARNED[kind].format(CHAINS[chain].id, vault)).get("data")
    except NodeError:
        return None
    apy = doc.get("apy") if isinstance(doc, dict) else None
    fine = isinstance(apy, int | float) and not isinstance(apy, bool) and -1 <= apy <= 1000    # false for NaN too
    return float(apy) if fine else None


def _vault(node: Node, chain: str, user: bytes, kind: str, vault: str, get: Get) -> Account | None:
    shares, asset = node.read([(vault, BALANCE, user), (vault, ASSET, b"")])
    if not shares.uint(0):
        return None
    worth = node.read([(vault, TO_ASSETS, word(shares.uint(0)))])[0].uint(0)
    token, named = _tokens(node, [asset.address(0), vault])
    usd, amount = aave.price(node, chain, token.address), worth / token.units
    line = Line(token.symbol, token.address, amount, None if usd is None else amount * usd, _earned(get, kind, chain, vault),
                basis=SEVEN_DAYS)
    return Account(VAULT, [line], [], None, named.symbol)


def read(node: Node, chain: str, address: str, where: Places, get: Get) -> tuple[list[Account], list[str]]:
    """The accounts of ``address``, and why each place that could not be read was not: one that fails hides no other."""
    user, accounts, faults = address_word(address), [], []
    reads = [(m, lambda m=m: _market(node, chain, user, m)) for m in where.markets]
    reads += [(v, lambda k=k, v=v: _vault(node, chain, user, k, v, get)) for k, v in where.vaults]
    for place, one in reads:
        try:
            accounts.append(one())
        except NodeError as e:
            faults.append(f"{place[:6]}…{place[-4:]}: {e}")
    return [a for a in accounts if a is not None], faults

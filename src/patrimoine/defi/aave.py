"""Aave v3: what an address has supplied and borrowed, at which rate, and how far it is from being liquidated.

The addresses are those of Aave's own address book (the npm package ``@aave-dao/aave-address-book`` 5.4.2, read on
2027-01-02). Only the addresses provider is pinned: it names the pool, the oracle and the data provider in use. Prices
are the ones of Aave's oracle, in dollars, because they are what decides a liquidation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .rpc import Node, NodeError, Words, address_word

NAME = "aave-v3"
PROVIDERS = {
    "ethereum": "0x2f39d218133afab8f2b819b1066c7e434ad94e9e",
    "base": "0xe20fcbdbffc4dd138ce8b2e6fbb6cb49777ad64d",
    "arbitrum": "0xa97684ead0e402dc232d5a977953df7ecbab3cdb",
    "optimism": "0xa97684ead0e402dc232d5a977953df7ecbab3cdb",
    "polygon": "0xa97684ead0e402dc232d5a977953df7ecbab3cdb",
}
GET_POOL, GET_ORACLE, GET_DATA_PROVIDER = "026b1d5f", "fca513a8", "e860accb"
ALL_RESERVES, USER_RESERVE, RESERVE_CONFIG, RESERVE_DATA = "b316ff89", "28dd2d01", "3e150141", "35ea6a75"
USER_ACCOUNT, ASSET_PRICE, PRICE_UNIT = "bf92857c", "b3596f07", "8c89b64f"
RAY, WAD, YEAR = 10**27, 10**18, 31_536_000
AGREES = 0.01    # the lines must add up to the protocol's own totals, to 1 %


@dataclass(frozen=True)
class Line:
    symbol: str
    asset: str
    amount: float
    usd: float
    rate: float          # over a year, compounded: 0.03 is 3 %. Rewards paid in another token are not in it
    collateral: bool = False


@dataclass(frozen=True)
class Account:
    supplied: list[Line]
    borrowed: list[Line]
    health_factor: float | None      # None without a debt

    @property
    def fall_to_liquidation(self) -> float | None:
        """By how much the whole collateral can fall, the debt not moving, before a liquidation: 0.25 is 25 %."""
        return None if self.health_factor is None else max(0.0, 1.0 - 1.0 / max(self.health_factor, 1.0))


def yearly(ray: int) -> float:
    if ray > 1000 * RAY:
        raise NodeError("Aave: a rate that cannot be")
    return (1.0 + ray / RAY / YEAR) ** YEAR - 1.0


def _agree(lines: list[Line], total: float, what: str) -> None:
    mine = sum(x.usd for x in lines)
    if abs(mine - total) > max(1.0, AGREES * total):
        raise NodeError(f"Aave: the {what} lines do not add up to its own total")


def _tokens(listed: Words) -> list[tuple[str, str]]:
    """The reserves of the market: each symbol and its token."""
    items = listed.at(0)
    found = (items.after(1).at(i) for i in range(items.uint(0)))
    return [(item.at(0).data().decode("utf-8", "replace"), item.address(1)) for item in found]


def _lines(symbol: str, asset: str, held: Words, of: list[Words], per: int) -> tuple[list[Line], list[Line]]:
    """What is supplied and what is borrowed of one token; ``of``: its configuration, its rates and its price."""
    config, reserve, price = of
    if config.uint(0) > 36:
        raise NodeError(f"Aave: {symbol} has impossible decimals")
    units, usd = 10 ** config.uint(0), price.uint(0) / per
    if not usd:
        raise NodeError(f"Aave's oracle has no price for {symbol}")
    has, owes = held.uint(0) / units, (held.uint(1) + held.uint(2)) / units
    return ([Line(symbol, asset, has, has * usd, yearly(reserve.uint(5)), bool(held.uint(8)))] if has else [],
            [Line(symbol, asset, owes, owes * usd, yearly(reserve.uint(6)))] if owes else [])


def _account(sides: list[tuple[list[Line], list[Line]]], totals: Words, per: int) -> Account:
    """The lines put together, checked against Aave's own totals."""
    supplied, borrowed = [x for one, _ in sides for x in one], [x for _, one in sides for x in one]
    _agree([x for x in supplied if x.collateral], totals.uint(0) / per, "collateral")
    _agree(borrowed, totals.uint(1) / per, "debt")
    return Account(supplied, borrowed, totals.uint(5) / WAD if totals.uint(1) else None)


def read(node: Node, chain: str, address: str) -> Account | None:
    """The account of ``address``; None when it holds nothing in Aave on this chain."""
    provider, user = PROVIDERS[chain], address_word(address)
    pool, oracle, data = (w.address(0) for w in node.read(
        [(provider, s, b"") for s in (GET_POOL, GET_ORACLE, GET_DATA_PROVIDER)]))
    listed, account, unit = node.read([(data, ALL_RESERVES, b""), (pool, USER_ACCOUNT, user), (oracle, PRICE_UNIT, b"")])
    tokens = _tokens(listed)
    mine = node.read([(data, USER_RESERVE, address_word(a) + user) for _, a in tokens])
    used = [(s, a, r) for (s, a), r in zip(tokens, mine, strict=True) if r.uint(0) or r.uint(1) or r.uint(2)]
    if not used:
        return None
    of = node.read([one for _, a, _ in used for one in (
        (data, RESERVE_CONFIG, address_word(a)), (data, RESERVE_DATA, address_word(a)), (oracle, ASSET_PRICE, address_word(a)))])
    per = unit.uint(0)
    if not per:
        raise NodeError("Aave's oracle gives no unit")
    return _account([_lines(s, a, r, of[3 * i:3 * i + 3], per) for i, (s, a, r) in enumerate(used)], account, per)

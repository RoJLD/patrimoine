from __future__ import annotations

from dataclasses import dataclass, field

from .model import AssetClass, Group, LiquidityTier
from .valuation import FxConverter, Money, PriceSource, PriceUnavailable, value_position

LIQUIDITY: dict[AssetClass, LiquidityTier] = {
    AssetClass.CRYPTO: LiquidityTier.LIQUID,
    AssetClass.STABLECOIN: LiquidityTier.LIQUID,
    AssetClass.EQUITY: LiquidityTier.LIQUID,
    AssetClass.CASH: LiquidityTier.LIQUID,
    AssetClass.REAL_ESTATE: LiquidityTier.ILLIQUID,
    AssetClass.FUND: LiquidityTier.ILLIQUID,
    AssetClass.OTHER: LiquidityTier.ILLIQUID,
}


def effective_ownership(group: Group, root_id: str, entity_id: str) -> float:
    if entity_id == root_id:
        return 1.0
    children = {(o.parent_id, o.child_id): o.pct for o in group.ownerships}
    # DFS from root, multiplying pct; assumes a tree (single path).
    # Group rejects cyclic ownership graphs at construction time, but we still guard
    # against revisiting a node here (defense in depth) so this terminates even if
    # ever handed a bad graph.
    stack: list[tuple[str, float]] = [(root_id, 1.0)]
    visited: set[str] = set()
    while stack:
        node, acc = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        for (p, c), pct in children.items():
            if p == node:
                if c == entity_id:
                    return acc * pct
                stack.append((c, acc * pct))
    return 0.0


def standalone_net_worth(group: Group, entity_id: str, source: PriceSource, fx: FxConverter) -> float:
    assets = sum(value_position(p, source, fx) for p in group.positions_of(entity_id))
    liabilities = sum(fx.to_eur(x.amount, x.currency) for x in group.liabilities_of(entity_id))
    return assets - liabilities


class _OncePerInstrument:
    """A price source asked once per instrument within one consolidation: a live source is not fetched twice, and
    every figure of the report uses the same price."""

    def __init__(self, source: PriceSource):
        self.source, self.seen, self.failed = source, {}, {}

    def unit_price(self, instrument: str) -> Money:
        if instrument in self.failed:
            raise self.failed[instrument]
        if instrument not in self.seen:
            try:
                self.seen[instrument] = self.source.unit_price(instrument)
            except (KeyError, PriceUnavailable) as e:
                self.failed[instrument] = e
                raise
        return self.seen[instrument]


@dataclass(frozen=True)
class Unpriced:
    """A line left out of the figures: an instrument, or a liability in a currency without a rate, and why."""

    name: str
    reason: str


@dataclass
class ConsolidatedReport:
    root_id: str
    net_worth_eur: float
    gross_assets_eur: float
    liabilities_eur: float
    by_entity: dict[str, float]
    by_asset_class: dict[AssetClass, float]
    by_liquidity: dict[LiquidityTier, float]
    by_currency: dict[str, float] = field(default_factory=dict)   # by the currency of each line's price
    by_line: dict[tuple[str, AssetClass], float] = field(default_factory=dict)   # an instrument over all its accounts
    debt_by_asset_class: dict[AssetClass, float] = field(default_factory=dict)   # the debts that move with a class
    unpriced: list[Unpriced] = field(default_factory=list)   # empty unless ``partial``: the figures lack these lines

    @property
    def complete(self) -> bool:
        return not self.unpriced


def consolidate(group: Group, root_id: str, source: PriceSource, fx: FxConverter,
                partial: bool = False) -> ConsolidatedReport:
    """The group's figures seen from ``root_id``. A line without a price or a rate fails; with ``partial``, it is left
    out and named in ``unpriced``, for whoever shows the figures to say that they are incomplete."""
    by_entity: dict[str, float] = {}
    by_asset_class: dict[AssetClass, float] = {}
    by_liquidity: dict[LiquidityTier, float] = {}
    by_currency: dict[str, float] = {}
    by_line: dict[tuple[str, AssetClass], float] = {}
    debts: dict[AssetClass, float] = {}
    gross_assets = 0.0
    source = _OncePerInstrument(source)
    liabilities_total = 0.0
    unpriced: dict[str, Unpriced] = {}

    def euros(name: str, amount) -> float | None:
        try:
            return amount()
        except (KeyError, PriceUnavailable) as err:
            if not partial:
                raise
            unpriced.setdefault(name, Unpriced(name, str(err.args[0] if err.args else err)))
            return None

    for e in group.entities:
        w = effective_ownership(group, root_id, e.id)
        if w == 0.0:
            continue
        by_entity[e.id] = 0.0
        for p in group.positions_of(e.id):
            full = euros(p.instrument, lambda p=p: value_position(p, source, fx))
            if full is None:
                continue
            v = w * full
            by_entity[e.id] += v
            gross_assets += v
            by_asset_class[p.asset_class] = by_asset_class.get(p.asset_class, 0.0) + v
            by_line[p.instrument, p.asset_class] = by_line.get((p.instrument, p.asset_class), 0.0) + v
            tier = LIQUIDITY[p.asset_class]
            by_liquidity[tier] = by_liquidity.get(tier, 0.0) + v
            ccy = source.unit_price(p.instrument).currency
            by_currency[ccy] = by_currency.get(ccy, 0.0) + v
        for x in group.liabilities_of(e.id):
            owed = euros(x.id, lambda x=x: fx.to_eur(x.amount, x.currency))
            if owed is not None:
                liabilities_total += w * owed
                by_entity[e.id] -= w * owed
                if x.asset_class is not None:
                    debts[x.asset_class] = debts.get(x.asset_class, 0.0) + w * owed

    net = sum(by_entity.values())
    return ConsolidatedReport(
        root_id=root_id,
        net_worth_eur=net,
        gross_assets_eur=gross_assets,
        liabilities_eur=liabilities_total,
        by_entity=by_entity,
        by_asset_class=by_asset_class,
        by_liquidity=by_liquidity,
        by_currency=by_currency,
        by_line=by_line,
        debt_by_asset_class=debts,
        unpriced=list(unpriced.values()),
    )

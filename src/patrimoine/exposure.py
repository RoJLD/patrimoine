"""The whole risk in one view (wi-patrimoine-global-risk): what the shares, the cryptos and the real money put in a fund
add up to, what the largest lines weigh, what declared shocks would cost and how much the whole swings in a year.

Arithmetic on the consolidated figures and on declared assumptions (``risk_model.yaml``), never a forecast: no history is
read, so there is no value at risk here. A fund run on paper is no asset: only money really paid into one is a line, of
the class ``fund``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .consolidate import ConsolidatedReport
from .model import AssetClass

# What moves with the markets, added up: the question no single tool of the owner's answered.
MARKET_CLASSES = (AssetClass.EQUITY, AssetClass.CRYPTO, AssetClass.FUND)
TOP_LINES = 5


class Scenario(BaseModel):
    """One shock: the share of its value each class gains (+) or loses (-), all on the same day."""

    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    shocks: dict[AssetClass, float] = Field(min_length=1)

    @field_validator("shocks")
    @classmethod
    def _at_most_all(cls, v: dict[AssetClass, float]) -> dict[AssetClass, float]:
        for ac, s in v.items():
            if not (math.isfinite(s) and s >= -1.0):
                raise ValueError(f"shock on {ac.value} is a fraction, -1 (all lost) or more, got {s}")
        return v


# Round orders of magnitude, used until risk_model.yaml declares its own ``scenarios``. Nobody estimated them.
DEFAULT_SCENARIOS = (
    Scenario(id="equity", label="Actions −40 %", shocks={AssetClass.EQUITY: -0.40}),
    Scenario(id="crypto", label="Cryptos −75 %", shocks={AssetClass.CRYPTO: -0.75}),
    Scenario(id="stablecoin", label="Stablecoins −10 %", shocks={AssetClass.STABLECOIN: -0.10}),
    Scenario(id="real_estate", label="Immobilier −20 %", shocks={AssetClass.REAL_ESTATE: -0.20}),
    Scenario(id="fund", label="Fonds perdu en entier", shocks={AssetClass.FUND: -1.0}),
    Scenario(id="all", label="Tout à la fois", shocks={
        AssetClass.EQUITY: -0.40, AssetClass.CRYPTO: -0.75, AssetClass.STABLECOIN: -0.10, AssetClass.REAL_ESTATE: -0.20,
        AssetClass.FUND: -1.0}),
)


class RiskAssumptions(BaseModel):
    """``risk_model.yaml`` as this view reads it: ``vols`` (yearly, a fraction; shared with ``optimize``),
    ``correlations`` (``equity/crypto: 0.5``) and ``scenarios``, each optional."""

    vols: dict[AssetClass, float] = {}
    correlations: dict[str, float] = {}
    scenarios: list[Scenario] | None = None

    @field_validator("vols")
    @classmethod
    def _vols(cls, v: dict[AssetClass, float]) -> dict[AssetClass, float]:
        for ac, s in v.items():
            if not (math.isfinite(s) and s >= 0.0):
                raise ValueError(f"vol for {ac.value} must be >= 0, got {s}")
        return v

    @model_validator(mode="after")
    def _check(self) -> RiskAssumptions:
        seen = set()
        for key, rho in self.correlations.items():
            pair = _pair(key)
            if pair in seen:
                raise ValueError(f"correlation {key} is given twice")
            seen.add(pair)
            if not -1.0 <= rho <= 1.0:
                raise ValueError(f"correlation {key} must be in [-1, 1], got {rho}")
        ids = [s.id for s in self.scenarios or []]
        if len(ids) != len(set(ids)):
            raise ValueError("two scenarios have the same id")
        return self

    def correlation(self, a: AssetClass, b: AssetClass) -> float | None:
        """1 for a class with itself, the declared figure for a pair, None when the owner said nothing of it."""
        if a is b:
            return 1.0
        return {_pair(k): v for k, v in self.correlations.items()}.get(frozenset((a, b)))


def _pair(key: str) -> frozenset[AssetClass]:
    pair = frozenset(AssetClass(x.strip()) for x in key.split("/"))
    if len(pair) != 2 or key.count("/") != 1:
        raise ValueError(f"correlation {key!r} names two different classes, as equity/crypto")
    return pair


@dataclass(frozen=True)
class LineWeight:
    instrument: str
    asset_class: AssetClass
    eur: float
    share_of_gross: float


@dataclass(frozen=True)
class StressResult:
    id: str
    label: str
    change_eur: float
    change_of_net: float | None       # None when there is no positive net worth to compare with
    net_worth_after_eur: float
    by_class: dict[AssetClass, float]
    unshocked: list[AssetClass]       # classes held that the scenario says nothing of: counted as unmoved, and named


@dataclass(frozen=True)
class Volatility:
    """One standard deviation over a year, from the declared figures."""

    eur: float
    of_net: float | None
    undiversified_eur: float                    # every class falling together: the upper bound
    contributions: dict[AssetClass, float]      # shares of the risk, adding up to 1 (empty when there is none)
    assumed_one: list[str]                      # the pairs without a declared correlation, taken as adding up


@dataclass(frozen=True)
class ExposureReport:
    gross_assets_eur: float
    net_worth_eur: float
    market_eur: float
    market_of_gross: float
    market_of_net: float | None
    debt_by_class: dict[AssetClass, float]      # the debts that move with a class, taken off the market exposure
    by_class: dict[AssetClass, float]           # the three market classes always, even at 0
    top_lines: list[LineWeight]
    foreign_currency_of_gross: float
    stress: list[StressResult]
    volatility: Volatility | None
    vols_missing: list[AssetClass] = field(default_factory=list)   # why there is no volatility
    default_scenarios: bool = True


def _of_net(amount: float, net: float) -> float | None:
    return amount / net if net > 0.0 else None


def net_by_class(report: ConsolidatedReport) -> dict[AssetClass, float]:
    """What a move of each class bears on: the assets, less the debts that move with them (negative: more owed than held)."""
    net = {ac: v for ac, v in report.by_asset_class.items() if v}
    for ac, owed in report.debt_by_asset_class.items():
        net[ac] = net.get(ac, 0.0) - owed
    return net


def stress(report: ConsolidatedReport, scenario: Scenario) -> StressResult:
    """A debt in euros stays whole when the assets fall; one that moves with a class (ETH borrowed) falls with it. No
    forced sale of a collateral is modelled."""
    held = net_by_class(report)
    change = {ac: held[ac] * s for ac, s in scenario.shocks.items() if ac in held}
    total = sum(change.values())
    return StressResult(
        id=scenario.id, label=scenario.label, change_eur=total, change_of_net=_of_net(total, report.net_worth_eur),
        net_worth_after_eur=report.net_worth_eur + total, by_class=change,
        unshocked=[ac for ac in held if ac not in scenario.shocks and ac is not AssetClass.CASH],
    )


def volatility(report: ConsolidatedReport, model: RiskAssumptions) -> Volatility:
    """A pair without a declared correlation adds up, whichever side each is on: a silence never lowers the risk shown."""
    risk = {ac: v * model.vols[ac] for ac, v in net_by_class(report).items() if v and model.vols[ac]}
    silent: list[str] = []
    row: dict[AssetClass, float] = {}
    for a, ra in risk.items():
        row[a] = 0.0
        for b, rb in risk.items():
            rho = model.correlation(a, b)
            if rho is None:
                rho = math.copysign(1.0, ra * rb)
                if a.value < b.value:
                    silent.append(f"{a.value}/{b.value}")
            row[a] += ra * rb * rho
    variance = sum(row.values())
    top = sum(abs(r) for r in risk.values())
    if variance < -1e-9 * top * top:
        raise ValueError("risk_model.yaml: these correlations cannot all hold together")
    variance = max(variance, 0.0)
    eur = math.sqrt(variance)
    return Volatility(
        eur=eur, of_net=_of_net(eur, report.net_worth_eur), undiversified_eur=top,
        contributions={a: r / variance for a, r in row.items()} if variance > 0.0 else {}, assumed_one=sorted(silent),
    )


def compute_exposure(report: ConsolidatedReport, model: RiskAssumptions) -> ExposureReport:
    gross, net = report.gross_assets_eur, report.net_worth_eur
    base = gross if gross > 0.0 else 1.0
    held = net_by_class(report)
    market = sum(held.get(ac, 0.0) for ac in MARKET_CLASSES)
    lines = [LineWeight(name, ac, v, v / base) for (name, ac), v in report.by_line.items() if ac is not AssetClass.CASH]
    lines.sort(key=lambda x: (-x.eur, x.instrument))
    missing = [ac for ac, v in held.items() if v and ac not in model.vols]
    scenarios = DEFAULT_SCENARIOS if model.scenarios is None else model.scenarios
    return ExposureReport(
        gross_assets_eur=gross, net_worth_eur=net, market_eur=market, market_of_gross=market / base,
        market_of_net=_of_net(market, net),
        debt_by_class=dict(report.debt_by_asset_class),
        by_class={**dict.fromkeys(MARKET_CLASSES, 0.0), **report.by_asset_class},
        top_lines=lines[:TOP_LINES],
        foreign_currency_of_gross=sum(v for c, v in report.by_currency.items() if c != "EUR") / base,
        stress=[stress(report, s) for s in scenarios],
        volatility=None if missing else volatility(report, model), vols_missing=missing,
        default_scenarios=model.scenarios is None,
    )

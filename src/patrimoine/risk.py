from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel, model_validator

from .consolidate import ConsolidatedReport
from .model import AssetClass, LiquidityTier

_TOL = 1e-9


class LimitKind(str, Enum):
    CLASS_MAX = "class_max"
    MIN_LIQUIDITY = "min_liquidity"


class LimitSet(BaseModel):
    class_max: dict[AssetClass, float] = {}
    min_liquidity: float = 0.0

    @model_validator(mode="after")
    def _validate(self) -> LimitSet:
        for cls, w in self.class_max.items():
            if not 0.0 <= w <= 1.0:
                raise ValueError(f"class_max[{cls.value}] must be in [0, 1], got {w}")
        if not 0.0 <= self.min_liquidity <= 1.0:
            raise ValueError(f"min_liquidity must be in [0, 1], got {self.min_liquidity}")
        return self


@dataclass(frozen=True)
class LimitCheck:
    kind: LimitKind
    label: str
    limit: float
    actual: float
    headroom_eur: float
    overage_pp: float
    breached: bool


@dataclass
class RiskReport:
    base_eur: float
    checks: list[LimitCheck]

    @property
    def breaches(self) -> list[LimitCheck]:
        return [c for c in self.checks if c.breached]


def compute_risk(report: ConsolidatedReport, limits: LimitSet) -> RiskReport:
    base = report.gross_assets_eur
    if base <= 0.0:
        return RiskReport(base_eur=0.0, checks=[])
    checks: list[LimitCheck] = []
    for cls, limit in limits.class_max.items():
        actual = report.by_asset_class.get(cls, 0.0) / base
        checks.append(
            LimitCheck(
                kind=LimitKind.CLASS_MAX, label=cls.value, limit=limit, actual=actual,
                headroom_eur=(limit - actual) * base, overage_pp=(actual - limit) * 100.0,
                breached=actual > limit + _TOL,
            )
        )
    if limits.min_liquidity > 0.0:
        liquid = report.by_liquidity.get(LiquidityTier.LIQUID, 0.0) / base
        checks.append(
            LimitCheck(
                kind=LimitKind.MIN_LIQUIDITY, label="liquidité", limit=limits.min_liquidity, actual=liquid,
                headroom_eur=(liquid - limits.min_liquidity) * base,
                overage_pp=(limits.min_liquidity - liquid) * 100.0,
                breached=liquid < limits.min_liquidity - _TOL,
            )
        )
    checks.sort(key=lambda c: c.overage_pp, reverse=True)
    return RiskReport(base_eur=base, checks=checks)

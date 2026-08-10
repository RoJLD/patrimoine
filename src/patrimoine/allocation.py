from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, model_validator

from .consolidate import ConsolidatedReport
from .model import AssetClass

_WEIGHT_SUM_TOL = 1e-6


class TargetAllocation(BaseModel):
    weights: dict[AssetClass, float]

    @model_validator(mode="after")
    def _validate_weights(self) -> TargetAllocation:
        for cls, w in self.weights.items():
            if not 0.0 <= w <= 1.0:
                raise ValueError(f"target weight for {cls.value} must be in [0, 1], got {w}")
        total = sum(self.weights.values())
        if abs(total - 1.0) > _WEIGHT_SUM_TOL:
            raise ValueError(f"target weights must sum to 1.0, got {total}")
        return self


@dataclass(frozen=True)
class ClassDrift:
    asset_class: AssetClass
    actual_weight: float
    target_weight: float
    drift_pp: float
    delta_eur: float


@dataclass
class DriftReport:
    base_eur: float
    drifts: list[ClassDrift]


def compute_drift(report: ConsolidatedReport, target: TargetAllocation) -> DriftReport:
    base = report.gross_assets_eur
    if base <= 0.0:
        return DriftReport(base_eur=0.0, drifts=[])
    classes = set(target.weights) | set(report.by_asset_class)
    drifts: list[ClassDrift] = []
    for cls in classes:
        actual_value = report.by_asset_class.get(cls, 0.0)
        actual_w = actual_value / base
        target_w = target.weights.get(cls, 0.0)
        drifts.append(
            ClassDrift(
                asset_class=cls,
                actual_weight=actual_w,
                target_weight=target_w,
                drift_pp=(actual_w - target_w) * 100.0,
                delta_eur=(target_w - actual_w) * base,
            )
        )
    drifts.sort(key=lambda d: abs(d.drift_pp), reverse=True)
    return DriftReport(base_eur=base, drifts=drifts)

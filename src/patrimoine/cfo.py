from __future__ import annotations

from dataclasses import dataclass

from .consolidate import ConsolidatedReport


@dataclass(frozen=True)
class CfoObservation:
    """A read-only advisory observation. It NEVER carries an action — the human exercises
    every real decision (invariants 5 & 11). There is deliberately no order/execute field."""
    kind: str
    message: str
    metric: float
    advisory: bool = True


def observe_concentration(report: ConsolidatedReport) -> CfoObservation:
    if report.gross_assets_eur <= 0.0 or not report.by_asset_class:
        return CfoObservation(kind="concentration",
                              message="Aucun actif à évaluer.", metric=0.0)
    top_class, top_value = max(report.by_asset_class.items(), key=lambda kv: kv[1])
    frac = top_value / report.gross_assets_eur
    return CfoObservation(
        kind="concentration",
        message=f"Concentration : {top_class.value} = {frac:.0%} des actifs bruts (observation, aucune action).",
        metric=frac,
    )


def observe(report: ConsolidatedReport) -> CfoObservation:
    return observe_concentration(report)

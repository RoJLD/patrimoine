from __future__ import annotations

from dataclasses import dataclass

from .allocation import DriftReport
from .consolidate import ConsolidatedReport
from .tax import TaxReport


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


def observe_drift(drift: DriftReport) -> CfoObservation:
    if not drift.drifts:
        return CfoObservation(kind="drift", message="Aucune allocation à comparer.", metric=0.0)
    top = drift.drifts[0]  # already sorted by |drift_pp| desc
    direction = "surpondéré" if top.drift_pp > 0 else "sous-pondéré"
    verb = "à alléger" if top.delta_eur < 0 else "à renforcer"
    return CfoObservation(
        kind="drift",
        message=(
            f"Dérive max : {top.asset_class.value} {direction} {top.drift_pp:+.1f}pp → "
            f"{top.delta_eur:+,.0f} € {verb} (observation, aucune action)."
        ),
        metric=abs(top.drift_pp),
    )


def observe_tax(tax: TaxReport) -> CfoObservation:
    message = (
        f"Impôt latent indicatif ~{tax.latent_tax_eur:,.0f} € → "
        f"net après impôt ~{tax.after_tax_net_worth_eur:,.0f} € "
        f"(indicatif, pas un conseil fiscal)."
    )
    if tax.unknown_cost_basis:
        message += f" {len(tax.unknown_cost_basis)} position(s) sans prix d'acquisition, exclue(s)."
    return CfoObservation(kind="tax", message=message, metric=tax.latent_tax_eur)

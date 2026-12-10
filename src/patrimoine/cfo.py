from __future__ import annotations

from dataclasses import dataclass

from .allocation import DriftReport
from .consolidate import ConsolidatedReport
from .optimizer import OptimizerProposal
from .proposal import CfoProposal
from .risk import LimitKind, RiskReport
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
    verb = "au-dessus de la cible" if top.delta_eur < 0 else "sous la cible"
    return CfoObservation(
        kind="drift",
        message=(
            f"Dérive max : {top.asset_class.value} {direction} {top.drift_pp:+.1f}pp → "
            f"écart {top.delta_eur:+,.0f} € ({verb} ; observation, aucune action)."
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


def observe_risk(report: RiskReport) -> CfoObservation:
    if not report.checks or report.base_eur == 0.0:
        return CfoObservation(kind="risk", message="Aucun actif à évaluer.", metric=0.0)
    breaches = report.breaches
    if not breaches:
        return CfoObservation(kind="risk", message="Toutes les limites respectées.", metric=0.0)
    worst = breaches[0]  # checks sorted by overage_pp desc -> breaches[0] is the worst breach
    if worst.kind == LimitKind.CLASS_MAX:
        verb = f"à ramener sous le plafond {worst.limit:.0%}"
    else:
        verb = f"à remonter au-dessus du plancher {worst.limit:.0%}"
    return CfoObservation(
        kind="risk",
        message=(
            f"Limite dépassée : {worst.label} à {worst.actual:.0%} — {verb} "
            f"({worst.headroom_eur:+,.0f} € d'écart à base constante, pas un retrait ; "
            f"observation, aucune action)."
        ),
        metric=worst.overage_pp,
    )


def observe_optimizer(proposal: OptimizerProposal) -> CfoObservation:
    top = proposal.proposals[0]  # sorted by weight desc
    return CfoObservation(
        kind="optimizer",
        message=(
            f"Budget de risque (forme close, bande ±{proposal.band_pct:.0%}) : "
            f"{top.asset_class.value} pondéré {top.weight:.0%} [{top.weight_low:.0%}–{top.weight_high:.0%}]. "
            f"⚠ corrélations nulles supposées → risque conjoint sous-estimé "
            f"(observation, aucune action, pas un optimum)."
        ),
        metric=top.weight,
    )


def observe_proposal(proposal: CfoProposal) -> CfoObservation:
    if not proposal.legs:
        return CfoObservation(kind="proposal", message="Aucun écart à la cible déclarée.", metric=0.0)
    top = proposal.legs[0]  # biggest drift (ranked by |drift_pp| desc)
    tax_note = ""
    if top.direction == "au-dessus de la cible" and top.latent_tax_eur > 0.0:
        tax_note = (f" — combler cet écart par une vente réaliserait ~{top.latent_tax_eur:,.0f} € "
                    "d'impôt latent (annotation indicative)")
    liq_note = "" if top.liquid else " ; classe ILLIQUIDE"
    return CfoObservation(
        kind="proposal",
        message=(
            f"Plus grand écart à la cible déclarée : {top.asset_class.value} {top.direction} de "
            f"{abs(top.delta_eur):,.0f} € (dérive {top.drift_pp:+.1f}pp){tax_note}{liq_note} "
            f"(calcul indicatif, pas un conseil, aucun ordre)."
        ),
        metric=abs(top.drift_pp),
    )

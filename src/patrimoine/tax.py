from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from .consolidate import effective_ownership
from .model import AssetClass, FiscalRegime, Group
from .valuation import FxConverter, PriceSource, value_position

# Transparent ORDER-OF-MAGNITUDE defaults, NOT tax law. Indicative only — see
# docs/specs/2026-08-10-patrimoine-latent-tax-design.md §3.6/§4 for what is
# deliberately out of scope. Known simplifications baked into these numbers:
#   - real_estate IR 0.362 (= 19% impot + 17.2% prelevements sociaux) ignores
#     the duree-based abattements (progressive relief for long holding periods).
#   - real_estate IS 0.25 ignores amortissements (depreciation deductions).
#   - equity IR 0.30 (PFU flat tax) ignores the PEA nuance (tax-advantaged
#     wrapper with its own regime).
#   - there is no loss-offset modeled anywhere: a negative gain always yields
#     tax 0.0, never a credit against other gains (see max(0.0, gain) below).
DEFAULT_RATES: dict[AssetClass, dict[FiscalRegime, float]] = {
    AssetClass.CRYPTO: {FiscalRegime.IR: 0.30, FiscalRegime.IS: 0.25},
    AssetClass.EQUITY: {FiscalRegime.IR: 0.30, FiscalRegime.IS: 0.25},
    AssetClass.REAL_ESTATE: {FiscalRegime.IR: 0.362, FiscalRegime.IS: 0.25},
    AssetClass.CASH: {FiscalRegime.IR: 0.0, FiscalRegime.IS: 0.0},
    AssetClass.OTHER: {FiscalRegime.IR: 0.30, FiscalRegime.IS: 0.25},
}


class TaxRuleSet(BaseModel):
    rates: dict[AssetClass, dict[FiscalRegime, float]]

    @classmethod
    def defaults(cls) -> TaxRuleSet:
        return cls(rates={ac: dict(regimes) for ac, regimes in DEFAULT_RATES.items()})

    def rate(self, asset_class: AssetClass, regime: FiscalRegime) -> float:
        return self.rates.get(asset_class, {}).get(regime, 0.0)


@dataclass
class TaxReport:
    gross_value_eur: float
    latent_gain_eur: float
    latent_tax_eur: float
    after_tax_net_worth_eur: float
    by_entity: dict[str, float]
    by_asset_class: dict[AssetClass, float]
    unknown_cost_basis: list[str]


def compute_latent_tax(
    group: Group,
    root_id: str,
    source: PriceSource,
    fx: FxConverter,
    rules: TaxRuleSet,
    net_worth_eur: float,
) -> TaxReport:
    gross_value = 0.0
    latent_gain = 0.0
    latent_tax = 0.0
    by_entity: dict[str, float] = {}
    by_asset_class: dict[AssetClass, float] = {}
    unknown: list[str] = []
    for e in group.entities:
        w = effective_ownership(group, root_id, e.id)
        if w == 0.0:
            continue
        for p in group.positions_of(e.id):
            value = value_position(p, source, fx)
            gross_value += w * value
            if p.cost_basis is None:
                unknown.append(p.instrument)
                continue
            gain = value - p.cost_basis
            rate = rules.rate(p.asset_class, e.fiscal_regime)
            tax = max(0.0, gain) * rate
            latent_gain += w * gain
            latent_tax += w * tax
            by_entity[e.id] = by_entity.get(e.id, 0.0) + w * tax
            by_asset_class[p.asset_class] = by_asset_class.get(p.asset_class, 0.0) + w * tax
    return TaxReport(
        gross_value_eur=gross_value,
        latent_gain_eur=latent_gain,
        latent_tax_eur=latent_tax,
        after_tax_net_worth_eur=net_worth_eur - latent_tax,
        by_entity=by_entity,
        by_asset_class=by_asset_class,
        unknown_cost_basis=unknown,
    )

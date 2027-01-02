from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from .consolidate import effective_ownership
from .model import AssetClass, FiscalRegime, Group
from .valuation import FxConverter, PriceSource, value_position

# Transparent ORDER-OF-MAGNITUDE defaults, NOT tax law. Indicative only — see
# the latent-tax design spec (docs/specs, §3.6/§4) for what is
# deliberately out of scope. Known simplifications baked into these numbers:
#   - real_estate IR 0.362 (= 19% impot + 17.2% prelevements sociaux) ignores
#     the duree-based abattements (progressive relief for long holding periods).
#   - real_estate IS 0.25 ignores amortissements (depreciation deductions).
#   - equity IR 0.314 (PFU flat tax: 12.8% impot + 18.6% prelevements sociaux)
#     ignores the PEA nuance (tax-advantaged wrapper with its own regime).
#   - IS 0.25 is the normal rate, never the reduced one small companies may have.
#   - there is no loss-offset modeled anywhere: a negative gain always yields
#     tax 0.0, never a credit against other gains (see max(0.0, gain) below).
DEFAULT_RATES: dict[AssetClass, dict[FiscalRegime, float]] = {
    AssetClass.CRYPTO: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.EQUITY: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.REAL_ESTATE: {FiscalRegime.IR: 0.362, FiscalRegime.IS: 0.25},
    AssetClass.CASH: {FiscalRegime.IR: 0.0, FiscalRegime.IS: 0.0},
    AssetClass.FUND: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
    AssetClass.OTHER: {FiscalRegime.IR: 0.314, FiscalRegime.IS: 0.25},
}

# The day the default rates were last compared with the law. The social levies on securities and digital assets went
# from 17.2% to 18.6% with the social security financing act for 2026 (loi n° 2025-1403), not those on real estate.
RATES_CHECKED = date(2026, 12, 26)


@dataclass(frozen=True)
class RateBasis:
    """Where a default rate comes from: its sum in words, and the articles it rests on ("CGI 200 A")."""

    text: str
    articles: tuple[str, ...]


_SOCIAL = ("CSS L. 136-6", "CSS L. 136-8", "CGI 235 ter")
_IS = RateBasis("25 % d'impôt sur les sociétés, taux normal", ("CGI 219",))
RATE_BASIS: dict[tuple[AssetClass, FiscalRegime], RateBasis] = {
    (AssetClass.CRYPTO, FiscalRegime.IR): RateBasis(
        "12,8 % d'impôt + 18,6 % de prélèvements sociaux", ("CGI 150 VH bis", "CGI 200 C", *_SOCIAL)),
    (AssetClass.EQUITY, FiscalRegime.IR): RateBasis(
        "12,8 % d'impôt + 18,6 % de prélèvements sociaux", ("CGI 150-0 A", "CGI 200 A", *_SOCIAL)),
    (AssetClass.REAL_ESTATE, FiscalRegime.IR): RateBasis(
        "19 % d'impôt + 17,2 % de prélèvements sociaux, sans abattement pour durée de détention",
        ("CGI 150 U", "CGI 200 B", "CSS L. 136-7", "CSS L. 136-8", "CGI 235 ter")),
    (AssetClass.FUND, FiscalRegime.IR): RateBasis(
        "par convention, le taux des titres ; le vôtre dépend de la forme du fonds", ()),
    (AssetClass.OTHER, FiscalRegime.IR): RateBasis(
        "par convention, le taux des titres ; le vôtre peut être différent", ()),
    (AssetClass.CRYPTO, FiscalRegime.IS): _IS,
    (AssetClass.EQUITY, FiscalRegime.IS): _IS,
    (AssetClass.REAL_ESTATE, FiscalRegime.IS): _IS,
    (AssetClass.FUND, FiscalRegime.IS): _IS,
    (AssetClass.OTHER, FiscalRegime.IS): _IS,
}


class TaxRuleSet(BaseModel):
    rates: dict[AssetClass, dict[FiscalRegime, float]]

    @classmethod
    def defaults(cls) -> TaxRuleSet:
        return cls(rates={ac: dict(regimes) for ac, regimes in DEFAULT_RATES.items()})

    def rate(self, asset_class: AssetClass, regime: FiscalRegime) -> float:
        return self.rates.get(asset_class, {}).get(regime, 0.0)

    def basis(self, asset_class: AssetClass, regime: FiscalRegime) -> RateBasis | None:
        """The law behind the rate; None for a rate of the owner's own (tax_rules.yaml) or a rate of zero."""
        if self.rate(asset_class, regime) != DEFAULT_RATES[asset_class][regime]:
            return None
        return RATE_BASIS.get((asset_class, regime))


@dataclass
class TaxReport:
    gross_value_eur: float
    latent_gain_eur: float
    latent_tax_eur: float
    after_tax_net_worth_eur: float
    by_entity: dict[str, float]
    by_asset_class: dict[AssetClass, float]
    unknown_cost_basis: list[str]
    rates_used: list[tuple[AssetClass, FiscalRegime]] = field(default_factory=list)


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
    used: dict[tuple[AssetClass, FiscalRegime], None] = {}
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
            used.setdefault((p.asset_class, e.fiscal_regime), None)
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
        rates_used=list(used),
    )

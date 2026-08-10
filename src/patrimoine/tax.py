from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from .model import AssetClass, FiscalRegime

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

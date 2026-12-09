from __future__ import annotations

from dataclasses import dataclass

from .allocation import DriftReport
from .consolidate import LIQUIDITY
from .model import AssetClass, LiquidityTier
from .tax import TaxReport


@dataclass(frozen=True)
class ProposalLeg:
    asset_class: AssetClass
    direction: str
    delta_eur: float
    drift_pp: float
    latent_tax_eur: float
    liquid: bool


@dataclass
class CfoProposal:
    base_eur: float
    legs: list[ProposalLeg]


def compute_proposal(drift: DriftReport, tax: TaxReport) -> CfoProposal:
    legs: list[ProposalLeg] = []
    for cd in drift.drifts:  # already sorted by |drift_pp| desc — rank by drift need, never by tax
        cls = cd.asset_class
        legs.append(
            ProposalLeg(
                asset_class=cls,
                direction="au-dessus de la cible" if cd.delta_eur < 0 else "sous la cible",
                delta_eur=cd.delta_eur,
                drift_pp=cd.drift_pp,
                latent_tax_eur=tax.by_asset_class.get(cls, 0.0),  # indicative annotation, not a ranking key
                liquid=LIQUIDITY.get(cls, LiquidityTier.ILLIQUID) == LiquidityTier.LIQUID,
            )
        )
    return CfoProposal(base_eur=drift.base_eur, legs=legs)

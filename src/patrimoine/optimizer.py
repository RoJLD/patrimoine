from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, model_validator

from .allocation import TargetAllocation
from .model import AssetClass


class RiskModel(BaseModel):
    vols: dict[AssetClass, float]

    @model_validator(mode="after")
    def _validate(self) -> RiskModel:
        if not self.vols:
            raise ValueError("risk model needs at least one asset-class vol")
        for cls, sigma in self.vols.items():
            if sigma <= 0.0:
                raise ValueError(f"vol for {cls.value} must be > 0, got {sigma}")
        return self


@dataclass(frozen=True)
class ClassProposal:
    asset_class: AssetClass
    weight: float
    weight_low: float
    weight_high: float
    risk_contribution_share: float


@dataclass
class OptimizerProposal:
    method: str
    band_pct: float
    proposals: list[ClassProposal]
    target: TargetAllocation
    assumptions: list[str]


def _weights(vols: dict[AssetClass, float]) -> dict[AssetClass, float]:
    inv = {cls: 1.0 / sigma for cls, sigma in vols.items()}
    total = sum(inv.values())
    return {cls: v / total for cls, v in inv.items()}


def optimize_risk_budget(model: RiskModel, band_pct: float = 0.25) -> OptimizerProposal:
    if not 0.0 <= band_pct < 1.0:
        raise ValueError(f"band_pct must be in [0, 1), got {band_pct}")
    vols = model.vols
    w = _weights(vols)
    rc = {cls: w[cls] * vols[cls] for cls in vols}
    rc_total = sum(rc.values())
    proposals: list[ClassProposal] = []
    for cls in vols:
        w_high = _weights({**vols, cls: vols[cls] * (1.0 - band_pct)})[cls]
        w_low = _weights({**vols, cls: vols[cls] * (1.0 + band_pct)})[cls]
        proposals.append(
            ClassProposal(
                asset_class=cls, weight=w[cls], weight_low=w_low, weight_high=w_high,
                risk_contribution_share=rc[cls] / rc_total,
            )
        )
    proposals.sort(key=lambda p: p.weight, reverse=True)
    assumptions = [
        (
            "Corrélations supposées NULLES : les classes corrélées positivement (crypto/equity) ont "
            "leur risque conjoint sous-estimé ; la concentration de risque réelle dépasse le budget déclaré."
        ),
        "Volatilités FOURNIES par l'utilisateur (risk_model.yaml) — aucun estimé historique ; garbage-in.",
        (
            "Les classes absentes de risk_model.yaml ne figurent PAS dans la proposition ; l'adopter comme "
            "cible complète impliquerait un poids 0 pour elles."
        ),
        "Règle de budget de risque en forme close (inverse-vol normalisé) — aucune optimisation, pas un optimum.",
    ]
    return OptimizerProposal(
        method="diagonal_risk_budget", band_pct=band_pct, proposals=proposals,
        target=TargetAllocation(weights=w), assumptions=assumptions,
    )

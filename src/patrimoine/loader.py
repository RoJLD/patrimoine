from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .allocation import TargetAllocation
from .exposure import RiskAssumptions
from .model import AssetClass, FiscalRegime, Group
from .optimizer import RiskModel
from .risk import LimitSet
from .sources.crypto import SpotRoute
from .sources.securities import SecurityRoute
from .tax import TaxRuleSet
from .valuation import DictPriceSource, Money, StaticFx


def load_group(path: str | Path) -> Group:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Group.model_validate(data)


def _optional(path: str | Path) -> dict:
    """The file's mapping; a file not made yet is an empty one (what it would have given is then refused by name)."""
    p = Path(path)
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def load_prices(path: str | Path) -> DictPriceSource:
    """The manual prices. A euro is worth one euro without being told so; the file may still say otherwise."""
    raw = _optional(path)
    return DictPriceSource({"EUR": Money(1.0, "EUR"), **{k: Money(**v) for k, v in raw.items()}})


def load_fx(path: str | Path) -> StaticFx:
    raw = _optional(path)
    return StaticFx({str(k): float(v) for k, v in raw.items()})


def load_target(path: str | Path) -> TargetAllocation:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return TargetAllocation(weights={AssetClass(k): float(v) for k, v in raw.items()})


def load_tax_rules(path: str | Path) -> TaxRuleSet:
    rules = TaxRuleSet.defaults()
    p = Path(path)
    if not p.exists():
        return rules
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if "pea_after_5_years" in raw:
        rules.pea_after = float(raw.pop("pea_after_5_years"))
    for ac_key, regimes in raw.items():
        ac = AssetClass(ac_key)
        for fr_key, value in regimes.items():
            rules.rates.setdefault(ac, {})[FiscalRegime(fr_key)] = float(value)
    return rules


def load_limits(path: str | Path) -> LimitSet:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return LimitSet.model_validate(raw)


def load_risk_model(path: str | Path) -> RiskModel:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return RiskModel.model_validate(raw)


def load_assumptions(path: str | Path) -> RiskAssumptions:
    """``risk_model.yaml`` for the whole-risk view; without the file, the default shocks and no volatility."""
    return RiskAssumptions.model_validate(_optional(path))


@dataclass
class SourceRoutes:
    securities: dict[str, SecurityRoute]
    crypto: dict[str, SpotRoute]


def load_sources(path: str | Path) -> SourceRoutes:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    securities = {k: SecurityRoute(**v) for k, v in (raw.get("securities") or {}).items()}
    crypto = {k: SpotRoute(**v) for k, v in (raw.get("crypto") or {}).items()}
    return SourceRoutes(securities=securities, crypto=crypto)

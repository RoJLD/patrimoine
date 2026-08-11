from __future__ import annotations

from pathlib import Path

import yaml

from .allocation import TargetAllocation
from .model import AssetClass, FiscalRegime, Group
from .optimizer import RiskModel
from .risk import LimitSet
from .tax import TaxRuleSet
from .valuation import DictPriceSource, Money, StaticFx


def load_group(path: str | Path) -> Group:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Group.model_validate(data)


def load_prices(path: str | Path) -> DictPriceSource:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return DictPriceSource({k: Money(**v) for k, v in raw.items()})


def load_fx(path: str | Path) -> StaticFx:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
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

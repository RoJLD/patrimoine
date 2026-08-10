from __future__ import annotations

from pathlib import Path

import yaml

from .model import Group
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

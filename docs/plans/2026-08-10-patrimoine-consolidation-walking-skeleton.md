# Patrimoine — Consolidation Walking Skeleton (tranche ①) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CLI that loads the group (Robin → holding → SCI), values its positions in EUR, produces the consolidated balance sheet (with inter-company elimination), broken down by entity / asset class / liquidity, and emits ONE read-only CFO observation.

**Architecture:** A new dedicated repo `patrimoine` (reference implementation of the multi-entity spine). A typed pydantic domain model instantiates the canonical ports (Entity/Ownership/Account/Position/Liability + ValuationSource/PriceSource/FxConverter + CfoObservation). Valuation is injectable (no network in tests); consolidation walks the ownership graph with proportional (à-la-quote-part) consolidation from the root, which is how inter-co participations are eliminated. A thin read-only CFO observation caps the stack.

**Tech Stack:** Python 3.12, pydantic v2, PyYAML, pytest, ruff. Dependency: `quant-marketdata` (git-URL pin) for live crypto valuation only.

## Global Constraints

- **Identity:** every commit as `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution (no `Co-Authored-By`, no "Generated with").
- **New dedicated repo `patrimoine`**, proprietary/private LICENSE.
- **Dependency:** `quant-marketdata` declared as an **optional `live` extra** (git-URL pin); tranche ① neither imports nor needs it (the crypto adapter is injectable) → the skeleton installs offline. `honest-*` NOT added in ①.
- **First-class data guardrail:** CODE is committed; REAL POSITIONS ARE NEVER committed. Real data lives under `data/` (git-ignored) or `$PATRIMOINE_DATA`. The repo ships only **synthetic fixtures** (`tests/fixtures/`).
- **No network in tests:** `PriceSource`/`FxConverter` are injectable Protocols; tests use canned fixtures.
- **CFO cap is read-only advisory ONLY** — never an order/act (invariants 5 & 11). `CfoObservation` has NO action/execute field.
- **Typed pydantic domain model.** Kùzu/graph-DB deferred. Dolibarr/OSS-accounting deferred to rung ③.
- **EUR base currency** via an injectable FX converter.
- **Branch discipline:** verify `git branch --show-current` before every commit; targeted `git add <paths>` only (never `-A`/`.`).

---

## File Structure

```
patrimoine/                         # new repo (created in T1)
├── pyproject.toml                  # deps, ruff, pytest config
├── LICENSE                         # proprietary
├── .gitignore                      # data/, .venv/, __pycache__, *.egg-info
├── README.md                       # stub
├── docs/
│   ├── specs/2026-08-10-patrimoine-consolidation-walking-skeleton-design.md   # moved in T1
│   └── plans/2026-08-10-patrimoine-consolidation-walking-skeleton.md          # this file, moved in T1
├── src/patrimoine/
│   ├── __init__.py
│   ├── model.py                    # T2 — domain types + enums + Group + validators
│   ├── valuation.py                # T3 — Money, PriceSource/FxConverter Protocols, value_position
│   ├── sources/__init__.py
│   ├── sources/crypto.py           # T3 — quant-marketdata adapter (injectable)
│   ├── consolidate.py              # T4 — effective_ownership, standalone/consolidated net worth
│   ├── cfo.py                      # T5 — CfoObservation (read-only)
│   ├── loader.py                   # T6 — YAML loading from data/
│   └── cli.py                      # T6 — `patrimoine consolidate`
├── tests/
│   ├── conftest.py                 # T2 — synthetic 3-entity Group fixture
│   ├── fixtures/                   # synthetic group.yaml, prices.yaml, fx.yaml
│   ├── test_model.py               # T2
│   ├── test_valuation.py           # T3
│   ├── test_consolidate.py         # T4
│   ├── test_cfo.py                 # T5
│   └── test_cli.py                 # T6
└── .github/workflows/ci.yml        # T6 — pytest + ruff
```

---

### Task 1: Repo scaffold + spec/plan relocation

**Files:**
- Create: `pyproject.toml`, `LICENSE`, `.gitignore`, `README.md`, `src/patrimoine/__init__.py`, `tests/test_smoke.py`
- Move: the spec + this plan into `docs/specs/` and `docs/plans/`

**Interfaces:**
- Produces: an installable package `patrimoine` (version `0.1.0`), importable as `import patrimoine`.

- [ ] **Step 1: Create the repo directory and init**

```bash
mkdir -p /c/Users/rdenis/VScode/patrimoine && cd /c/Users/rdenis/VScode/patrimoine
git init
git config user.email "roblastar@live.fr"
git config user.name "Robin DENIS"
mkdir -p src/patrimoine src/patrimoine/sources tests/fixtures docs/specs docs/plans .github/workflows
```

- [ ] **Step 2: Write `pyproject.toml`**

```toml
[project]
name = "patrimoine"
version = "0.1.0"
description = "Multi-entity personal-wealth consolidation (reference implementation of the spine)."
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.6",
    "PyYAML>=6.0",
]

[project.optional-dependencies]
# Live crypto valuation (rung 2+): the quant-marketdata adapter is INJECTABLE, so
# tranche 1 neither imports nor needs it — kept an optional extra so the skeleton
# installs offline. The git-URL pin is still declared (honours the L0-pin constraint).
live = ["quant-marketdata @ git+https://github.com/RoJLD/quant-marketdata.git@v0.2.0"]
dev = ["pytest>=8.0", "ruff>=0.5"]

[project.scripts]
patrimoine = "patrimoine.cli:main"

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
line-length = 100
src = ["src", "tests"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 3: Write `LICENSE` (proprietary), `.gitignore`, `README.md`**

`.gitignore`:
```
data/
.venv/
__pycache__/
*.egg-info/
.pytest_cache/
.ruff_cache/
*.json
!tests/fixtures/*.json
```

`LICENSE` (first line): `Copyright (c) 2026 Robin DENIS. All rights reserved. Proprietary and confidential — not licensed for redistribution.`

`README.md`: one paragraph — what it is (multi-entity wealth consolidation), the data guardrail (real positions never committed), how to run (`patrimoine consolidate --data <dir> --offline`).

- [ ] **Step 4: Write `src/patrimoine/__init__.py` and the smoke test**

`src/patrimoine/__init__.py`:
```python
__version__ = "0.1.0"
```

`tests/test_smoke.py`:
```python
import patrimoine


def test_package_imports_and_has_version():
    assert patrimoine.__version__ == "0.1.0"
```

- [ ] **Step 5: Move the spec and this plan into the repo**

```bash
cp /c/Users/rdenis/VScode/Quant-lab/docs/specs/2026-08-10-patrimoine-consolidation-walking-skeleton-design.md docs/specs/
cp /c/Users/rdenis/VScode/Quant-lab/docs/plans/2026-08-10-patrimoine-consolidation-walking-skeleton.md docs/plans/
```

- [ ] **Step 6: Install, run the smoke test**

Run: `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && .venv/Scripts/python -m pytest tests/test_smoke.py -v`
Expected: PASS (1 test). `.[dev]` installs offline-friendly deps only (pydantic, PyYAML, pytest, ruff); the live crypto extra (`.[dev,live]`, which fetches quant-marketdata from git) is a later rung and is NOT needed for ①. If PyPI itself is unreachable in this environment, surface it as BLOCKED — do not vendor copies.

- [ ] **Step 7: Verify identity, then commit**

```bash
git config user.email   # must print roblastar@live.fr
git add pyproject.toml LICENSE .gitignore README.md src/patrimoine/__init__.py tests/test_smoke.py docs/
git commit -m "chore: scaffold patrimoine repo (multi-entity wealth consolidation skeleton)"
```

---

### Task 2: Typed domain model

**Files:**
- Create: `src/patrimoine/model.py`, `tests/conftest.py`, `tests/fixtures/group.yaml`
- Test: `tests/test_model.py`

**Interfaces:**
- Produces:
  - Enums `EntityKind{PERSONNE_PHYSIQUE,HOLDING,SCI}`, `FiscalRegime{IR,IS}`, `AccountKind{CTO,PEA,CRYPTO_WALLET,BANK,REAL_ESTATE,LOAN}`, `AssetClass{CRYPTO,EQUITY,CASH,REAL_ESTATE,OTHER}`, `LiquidityTier{LIQUID,ILLIQUID}` (all `str, Enum`).
  - `Entity(id, name, kind, fiscal_regime, currency="EUR")`
  - `Ownership(parent_id, child_id, pct)` — pct ∈ [0,1]
  - `Account(id, entity_id, kind, label, currency="EUR")`
  - `Position(account_id, instrument, quantity, asset_class, cost_basis=None)`
  - `Liability(id, entity_id, label, amount, currency="EUR")`
  - `Group(entities, ownerships, accounts, positions, liabilities=[])` with referential-integrity + no-participation-as-position validation; helpers `entity_ids() -> set[str]`, `accounts_of(entity_id) -> list[Account]`, `positions_of(entity_id) -> list[Position]`, `liabilities_of(entity_id) -> list[Liability]`.
  - `synthetic_group()` fixture returning a valid 3-entity `Group`.

- [ ] **Step 1: Write the failing tests**

`tests/test_model.py`:
```python
import pytest
from patrimoine.model import (
    Group, Entity, Ownership, Account, Position,
    EntityKind, FiscalRegime, AccountKind, AssetClass,
)


def test_synthetic_group_is_valid(synthetic_group):
    g = synthetic_group
    assert g.entity_ids() == {"robin", "holding", "sci"}
    assert len(g.accounts_of("sci")) >= 1


def test_ownership_pct_must_be_a_fraction():
    with pytest.raises(ValueError):
        Ownership(parent_id="a", child_id="b", pct=1.5)


def test_account_referential_integrity_is_enforced():
    with pytest.raises(ValueError):
        Group(
            entities=[Entity(id="robin", name="Robin", kind=EntityKind.PERSONNE_PHYSIQUE,
                             fiscal_regime=FiscalRegime.IR)],
            ownerships=[],
            accounts=[Account(id="a1", entity_id="ghost", kind=AccountKind.BANK, label="x")],
            positions=[],
        )


def test_position_may_not_represent_another_entity(synthetic_group):
    # a participation must be an Ownership edge, never a Position (elimination guardrail)
    g = synthetic_group.model_dump()
    g["positions"].append({"account_id": "holding_cto", "instrument": "sci",
                           "quantity": 1.0, "asset_class": "equity"})
    with pytest.raises(ValueError):
        Group.model_validate(g)
```

`tests/conftest.py`:
```python
import pytest
from patrimoine.model import synthetic_group as _synthetic_group


@pytest.fixture
def synthetic_group():
    return _synthetic_group()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_model.py -v`
Expected: FAIL (ImportError — `patrimoine.model` not found).

- [ ] **Step 3: Write `src/patrimoine/model.py`**

```python
from __future__ import annotations
from enum import Enum
from pydantic import BaseModel, field_validator, model_validator


class EntityKind(str, Enum):
    PERSONNE_PHYSIQUE = "personne_physique"
    HOLDING = "holding"
    SCI = "sci"


class FiscalRegime(str, Enum):
    IR = "IR"
    IS = "IS"


class AccountKind(str, Enum):
    CTO = "cto"
    PEA = "pea"
    CRYPTO_WALLET = "crypto_wallet"
    BANK = "bank"
    REAL_ESTATE = "real_estate"
    LOAN = "loan"


class AssetClass(str, Enum):
    CRYPTO = "crypto"
    EQUITY = "equity"
    CASH = "cash"
    REAL_ESTATE = "real_estate"
    OTHER = "other"


class LiquidityTier(str, Enum):
    LIQUID = "liquid"
    ILLIQUID = "illiquid"


class Entity(BaseModel):
    id: str
    name: str
    kind: EntityKind
    fiscal_regime: FiscalRegime
    currency: str = "EUR"


class Ownership(BaseModel):
    parent_id: str
    child_id: str
    pct: float

    @field_validator("pct")
    @classmethod
    def _pct_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("pct must be in [0, 1]")
        return v


class Account(BaseModel):
    id: str
    entity_id: str
    kind: AccountKind
    label: str
    currency: str = "EUR"


class Position(BaseModel):
    account_id: str
    instrument: str
    quantity: float
    asset_class: AssetClass
    cost_basis: float | None = None


class Liability(BaseModel):
    id: str
    entity_id: str
    label: str
    amount: float
    currency: str = "EUR"


class Group(BaseModel):
    entities: list[Entity]
    ownerships: list[Ownership]
    accounts: list[Account]
    positions: list[Position]
    liabilities: list[Liability] = []

    def entity_ids(self) -> set[str]:
        return {e.id for e in self.entities}

    def accounts_of(self, entity_id: str) -> list[Account]:
        return [a for a in self.accounts if a.entity_id == entity_id]

    def positions_of(self, entity_id: str) -> list[Position]:
        account_ids = {a.id for a in self.accounts_of(entity_id)}
        return [p for p in self.positions if p.account_id in account_ids]

    def liabilities_of(self, entity_id: str) -> list[Liability]:
        return [x for x in self.liabilities if x.entity_id == entity_id]

    @model_validator(mode="after")
    def _referential_integrity(self) -> "Group":
        ids = self.entity_ids()
        account_ids = {a.id for a in self.accounts}
        for a in self.accounts:
            if a.entity_id not in ids:
                raise ValueError(f"account {a.id} references unknown entity {a.entity_id}")
        for p in self.positions:
            if p.account_id not in account_ids:
                raise ValueError(f"position references unknown account {p.account_id}")
            if p.instrument in ids:
                raise ValueError(
                    f"position instrument {p.instrument!r} is an entity — "
                    "participations must be Ownership edges, not Positions"
                )
        for o in self.ownerships:
            if o.parent_id not in ids or o.child_id not in ids:
                raise ValueError(f"ownership references unknown entity: {o}")
        for x in self.liabilities:
            if x.entity_id not in ids:
                raise ValueError(f"liability {x.id} references unknown entity {x.entity_id}")
        return self


def synthetic_group() -> Group:
    """A valid 3-entity group: Robin owns 100% of the holding; the holding owns 60% of the SCI."""
    return Group(
        entities=[
            Entity(id="robin", name="Robin", kind=EntityKind.PERSONNE_PHYSIQUE, fiscal_regime=FiscalRegime.IR),
            Entity(id="holding", name="Holding", kind=EntityKind.HOLDING, fiscal_regime=FiscalRegime.IS),
            Entity(id="sci", name="SCI", kind=EntityKind.SCI, fiscal_regime=FiscalRegime.IS),
        ],
        ownerships=[
            Ownership(parent_id="robin", child_id="holding", pct=1.0),
            Ownership(parent_id="holding", child_id="sci", pct=0.60),
        ],
        accounts=[
            Account(id="robin_crypto", entity_id="robin", kind=AccountKind.CRYPTO_WALLET, label="BTC wallet"),
            Account(id="robin_pea", entity_id="robin", kind=AccountKind.PEA, label="PEA"),
            Account(id="robin_bank", entity_id="robin", kind=AccountKind.BANK, label="Cash"),
            Account(id="holding_cto", entity_id="holding", kind=AccountKind.CTO, label="CTO"),
            Account(id="sci_immo", entity_id="sci", kind=AccountKind.REAL_ESTATE, label="Appartement"),
        ],
        positions=[
            Position(account_id="robin_crypto", instrument="BTC", quantity=0.5, asset_class=AssetClass.CRYPTO),
            Position(account_id="robin_pea", instrument="CW8", quantity=100.0, asset_class=AssetClass.EQUITY),
            Position(account_id="robin_bank", instrument="EUR", quantity=20000.0, asset_class=AssetClass.CASH),
            Position(account_id="holding_cto", instrument="AAPL", quantity=50.0, asset_class=AssetClass.EQUITY),
            Position(account_id="sci_immo", instrument="APPT_LYON", quantity=1.0, asset_class=AssetClass.REAL_ESTATE),
        ],
        liabilities=[
            Liability(id="sci_loan", entity_id="sci", label="Prêt immo", amount=150000.0),
        ],
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_model.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Write the fixture file `tests/fixtures/group.yaml`** (YAML mirror of `synthetic_group()`, used by T6's e2e). Enum values are their `str` values. Verify it round-trips with `python -c "from patrimoine.loader import load_group; load_group('tests/fixtures/group.yaml')"` after T6 exists; for now just create it:

```yaml
entities:
  - {id: robin,   name: Robin,   kind: personne_physique, fiscal_regime: IR}
  - {id: holding, name: Holding, kind: holding,           fiscal_regime: IS}
  - {id: sci,     name: SCI,     kind: sci,               fiscal_regime: IS}
ownerships:
  - {parent_id: robin,   child_id: holding, pct: 1.0}
  - {parent_id: holding, child_id: sci,     pct: 0.60}
accounts:
  - {id: robin_crypto, entity_id: robin,   kind: crypto_wallet, label: "BTC wallet"}
  - {id: robin_pea,    entity_id: robin,   kind: pea,           label: "PEA"}
  - {id: robin_bank,   entity_id: robin,   kind: bank,          label: "Cash"}
  - {id: holding_cto,  entity_id: holding, kind: cto,           label: "CTO"}
  - {id: sci_immo,     entity_id: sci,     kind: real_estate,   label: "Appartement"}
positions:
  - {account_id: robin_crypto, instrument: BTC,       quantity: 0.5,   asset_class: crypto}
  - {account_id: robin_pea,    instrument: CW8,       quantity: 100.0, asset_class: equity}
  - {account_id: robin_bank,   instrument: EUR,       quantity: 20000.0, asset_class: cash}
  - {account_id: holding_cto,  instrument: AAPL,      quantity: 50.0,  asset_class: equity}
  - {account_id: sci_immo,     instrument: APPT_LYON, quantity: 1.0,   asset_class: real_estate}
liabilities:
  - {id: sci_loan, entity_id: sci, label: "Prêt immo", amount: 150000.0}
```

- [ ] **Step 6: Verify identity, then commit**

```bash
git add src/patrimoine/model.py tests/conftest.py tests/test_model.py tests/fixtures/group.yaml
git commit -m "feat: typed domain model (entities, ownership, accounts, positions) + integrity validation"
```

---

### Task 3: Valuation — Protocols + EUR conversion + crypto adapter

**Files:**
- Create: `src/patrimoine/valuation.py`, `src/patrimoine/sources/__init__.py`, `src/patrimoine/sources/crypto.py`
- Test: `tests/test_valuation.py`

**Interfaces:**
- Consumes: `patrimoine.model.Position`.
- Produces:
  - `Money(amount: float, currency: str)` (frozen dataclass).
  - `PriceSource` Protocol: `unit_price(instrument: str) -> Money`.
  - `FxConverter` Protocol: `to_eur(amount: float, currency: str) -> float`.
  - `DictPriceSource(prices: dict[str, Money])`.
  - `CompositePriceSource(sources: list[PriceSource])` — first source that has the instrument wins; raises `KeyError` if none.
  - `StaticFx(rates: dict[str, float])` — `rates` maps currency→EUR multiplier; EUR is implicitly 1.0.
  - `value_position(position: Position, source: PriceSource, fx: FxConverter) -> float` (EUR).
  - `sources.crypto.QuantMarketDataPriceSource(quote_fn: Callable[[str], Money])` — injectable; wraps quant-marketdata live quotes in production.

- [ ] **Step 1: Write the failing tests**

`tests/test_valuation.py`:
```python
import pytest
from patrimoine.model import Position, AssetClass
from patrimoine.valuation import (
    Money, DictPriceSource, CompositePriceSource, StaticFx, value_position,
)
from patrimoine.sources.crypto import QuantMarketDataPriceSource


def test_value_position_converts_to_eur():
    src = DictPriceSource({"AAPL": Money(200.0, "USD")})
    fx = StaticFx({"USD": 0.90})
    pos = Position(account_id="a", instrument="AAPL", quantity=50.0, asset_class=AssetClass.EQUITY)
    assert value_position(pos, src, fx) == pytest.approx(200.0 * 0.90 * 50.0)


def test_eur_needs_no_fx_rate():
    src = DictPriceSource({"EUR": Money(1.0, "EUR")})
    fx = StaticFx({})
    pos = Position(account_id="a", instrument="EUR", quantity=20000.0, asset_class=AssetClass.CASH)
    assert value_position(pos, src, fx) == pytest.approx(20000.0)


def test_composite_source_falls_through_then_raises():
    a = DictPriceSource({"BTC": Money(60000.0, "USD")})
    b = DictPriceSource({"AAPL": Money(200.0, "USD")})
    comp = CompositePriceSource([a, b])
    assert comp.unit_price("AAPL") == Money(200.0, "USD")
    with pytest.raises(KeyError):
        comp.unit_price("UNKNOWN")


def test_crypto_adapter_uses_injected_quote_fn_no_network():
    calls = []
    def fake_quote(instrument):
        calls.append(instrument)
        return Money(60000.0, "USD")
    src = QuantMarketDataPriceSource(fake_quote)
    assert src.unit_price("BTC") == Money(60000.0, "USD")
    assert calls == ["BTC"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_valuation.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Write `src/patrimoine/valuation.py`**

```python
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from .model import Position


@dataclass(frozen=True)
class Money:
    amount: float
    currency: str


@runtime_checkable
class PriceSource(Protocol):
    def unit_price(self, instrument: str) -> Money: ...


@runtime_checkable
class FxConverter(Protocol):
    def to_eur(self, amount: float, currency: str) -> float: ...


@dataclass
class DictPriceSource:
    prices: dict[str, Money]

    def unit_price(self, instrument: str) -> Money:
        if instrument not in self.prices:
            raise KeyError(f"no price for instrument {instrument!r}")
        return self.prices[instrument]


@dataclass
class CompositePriceSource:
    sources: list[PriceSource]

    def unit_price(self, instrument: str) -> Money:
        for s in self.sources:
            try:
                return s.unit_price(instrument)
            except KeyError:
                continue
        raise KeyError(f"no source priced instrument {instrument!r}")


@dataclass
class StaticFx:
    rates: dict[str, float]

    def to_eur(self, amount: float, currency: str) -> float:
        if currency == "EUR":
            return amount
        if currency not in self.rates:
            raise KeyError(f"no FX rate for {currency!r}")
        return amount * self.rates[currency]


def value_position(position: Position, source: PriceSource, fx: FxConverter) -> float:
    m = source.unit_price(position.instrument)
    return fx.to_eur(m.amount, m.currency) * position.quantity
```

- [ ] **Step 4: Write `src/patrimoine/sources/__init__.py` (empty) and `src/patrimoine/sources/crypto.py`**

```python
from __future__ import annotations
from collections.abc import Callable
from ..valuation import Money


class QuantMarketDataPriceSource:
    """Adapter over quant-marketdata live quotes. `quote_fn` is injected so tests never hit the network.
    In production, wire `quote_fn` to quant-marketdata's live-quote call returning a Money."""

    def __init__(self, quote_fn: Callable[[str], Money]) -> None:
        self._quote_fn = quote_fn

    def unit_price(self, instrument: str) -> Money:
        return self._quote_fn(instrument)
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_valuation.py -v`
Expected: PASS (4 tests).

- [ ] **Step 6: Verify identity, then commit**

```bash
git add src/patrimoine/valuation.py src/patrimoine/sources/ tests/test_valuation.py
git commit -m "feat: injectable valuation (Money, PriceSource/FxConverter, EUR conversion, crypto adapter)"
```

---

### Task 4: Consolidation — effective ownership + inter-co elimination

**Files:**
- Create: `src/patrimoine/consolidate.py`
- Test: `tests/test_consolidate.py`

**Interfaces:**
- Consumes: `Group`, `AssetClass`, `LiquidityTier` (model); `PriceSource`, `FxConverter`, `value_position` (valuation).
- Produces:
  - `effective_ownership(group: Group, root_id: str, entity_id: str) -> float` — product of pct along the ownership path root→entity (root→root = 1.0; unreachable = 0.0).
  - `standalone_net_worth(group, entity_id, source, fx) -> float` — Σ(positions valued) + (cash is a position) − Σ(liabilities converted to EUR), that entity only.
  - `ConsolidatedReport(root_id, net_worth_eur, gross_assets_eur, liabilities_eur, by_entity, by_asset_class, by_liquidity)`.
  - `consolidate(group, root_id, source, fx) -> ConsolidatedReport` — proportional consolidation from the root (this IS the inter-co elimination: each entity counted once, weighted by the root's effective economic ownership; participations are edges, never assets).
  - `LIQUIDITY: dict[AssetClass, LiquidityTier]`.

- [ ] **Step 1: Write the failing tests**

`tests/test_consolidate.py`:
```python
import pytest
from patrimoine.valuation import Money, DictPriceSource, StaticFx
from patrimoine.consolidate import (
    effective_ownership, standalone_net_worth, consolidate,
)
from patrimoine.model import AssetClass, LiquidityTier


PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"),
    "CW8": Money(20.0, "EUR"),
    "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"),
    "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})


def test_effective_ownership_multiplies_along_the_path(synthetic_group):
    assert effective_ownership(synthetic_group, "robin", "robin") == 1.0
    assert effective_ownership(synthetic_group, "robin", "holding") == 1.0
    assert effective_ownership(synthetic_group, "robin", "sci") == pytest.approx(0.60)


def test_standalone_net_worth_sums_assets_minus_liabilities(synthetic_group):
    # SCI: 1 * 300000 real estate  -  150000 loan  = 150000
    assert standalone_net_worth(synthetic_group, "sci", PRICES, FX) == pytest.approx(150000.0)


def test_consolidation_eliminates_inter_co_by_proportional_weighting(synthetic_group):
    # robin standalone = 0.5*60000 + 100*20 + 20000 = 52000
    # holding standalone = 50*180 = 9000
    # sci standalone = 150000, held at 0.60 -> 90000
    # consolidated = 52000 + 1.0*9000 + 0.60*150000 = 151000
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    assert r.net_worth_eur == pytest.approx(151000.0)
    assert r.by_entity["sci"] == pytest.approx(90000.0)
    # naive (wrong) summation at 100% would give 52000+9000+150000 = 211000
    assert r.net_worth_eur != pytest.approx(211000.0)


def test_breakdowns_by_asset_class_and_liquidity(synthetic_group):
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    # real estate gross = 0.60 * 300000 = 180000 ; it is illiquid
    assert r.by_asset_class[AssetClass.REAL_ESTATE] == pytest.approx(180000.0)
    assert r.by_liquidity[LiquidityTier.ILLIQUID] == pytest.approx(180000.0)
    # gross assets = 30000(btc)+2000(cw8)+20000(cash)+9000(aapl)+180000(immo) = 241000
    assert r.gross_assets_eur == pytest.approx(241000.0)
    assert r.liabilities_eur == pytest.approx(0.60 * 150000.0)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_consolidate.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Write `src/patrimoine/consolidate.py`**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from .model import Group, AssetClass, LiquidityTier
from .valuation import PriceSource, FxConverter, value_position


LIQUIDITY: dict[AssetClass, LiquidityTier] = {
    AssetClass.CRYPTO: LiquidityTier.LIQUID,
    AssetClass.EQUITY: LiquidityTier.LIQUID,
    AssetClass.CASH: LiquidityTier.LIQUID,
    AssetClass.REAL_ESTATE: LiquidityTier.ILLIQUID,
    AssetClass.OTHER: LiquidityTier.ILLIQUID,
}


def effective_ownership(group: Group, root_id: str, entity_id: str) -> float:
    if entity_id == root_id:
        return 1.0
    children = {(o.parent_id, o.child_id): o.pct for o in group.ownerships}
    # DFS from root, multiplying pct; assumes a tree (single path).
    stack: list[tuple[str, float]] = [(root_id, 1.0)]
    while stack:
        node, acc = stack.pop()
        for (p, c), pct in children.items():
            if p == node:
                if c == entity_id:
                    return acc * pct
                stack.append((c, acc * pct))
    return 0.0


def standalone_net_worth(group: Group, entity_id: str, source: PriceSource, fx: FxConverter) -> float:
    assets = sum(value_position(p, source, fx) for p in group.positions_of(entity_id))
    liabilities = sum(fx.to_eur(x.amount, x.currency) for x in group.liabilities_of(entity_id))
    return assets - liabilities


@dataclass
class ConsolidatedReport:
    root_id: str
    net_worth_eur: float
    gross_assets_eur: float
    liabilities_eur: float
    by_entity: dict[str, float]
    by_asset_class: dict[AssetClass, float]
    by_liquidity: dict[LiquidityTier, float]


def consolidate(group: Group, root_id: str, source: PriceSource, fx: FxConverter) -> ConsolidatedReport:
    by_entity: dict[str, float] = {}
    by_asset_class: dict[AssetClass, float] = {}
    by_liquidity: dict[LiquidityTier, float] = {}
    gross_assets = 0.0
    liabilities_total = 0.0

    for e in group.entities:
        w = effective_ownership(group, root_id, e.id)
        if w == 0.0:
            continue
        by_entity[e.id] = w * standalone_net_worth(group, e.id, source, fx)
        for p in group.positions_of(e.id):
            v = w * value_position(p, source, fx)
            gross_assets += v
            by_asset_class[p.asset_class] = by_asset_class.get(p.asset_class, 0.0) + v
            tier = LIQUIDITY[p.asset_class]
            by_liquidity[tier] = by_liquidity.get(tier, 0.0) + v
        for x in group.liabilities_of(e.id):
            liabilities_total += w * fx.to_eur(x.amount, x.currency)

    net = sum(by_entity.values())
    return ConsolidatedReport(
        root_id=root_id,
        net_worth_eur=net,
        gross_assets_eur=gross_assets,
        liabilities_eur=liabilities_total,
        by_entity=by_entity,
        by_asset_class=by_asset_class,
        by_liquidity=by_liquidity,
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_consolidate.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Verify identity, then commit**

```bash
git add src/patrimoine/consolidate.py tests/test_consolidate.py
git commit -m "feat: consolidation with proportional inter-co elimination + entity/class/liquidity breakdowns"
```

---

### Task 5: CFO observation (read-only)

**Files:**
- Create: `src/patrimoine/cfo.py`
- Test: `tests/test_cfo.py`

**Interfaces:**
- Consumes: `ConsolidatedReport`, `AssetClass` (consolidate/model).
- Produces:
  - `CfoObservation(kind: str, message: str, metric: float, advisory: bool = True)` (frozen dataclass; there is NO action/execute field, by design).
  - `observe_concentration(report: ConsolidatedReport) -> CfoObservation` — metric = largest asset class as a fraction of gross assets.
  - `observe(report: ConsolidatedReport) -> CfoObservation` — returns the primary observation (concentration).

- [ ] **Step 1: Write the failing tests**

`tests/test_cfo.py`:
```python
import dataclasses
from patrimoine.valuation import DictPriceSource, Money, StaticFx
from patrimoine.consolidate import consolidate
from patrimoine.cfo import CfoObservation, observe, observe_concentration


PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})


def test_concentration_is_the_largest_asset_class_fraction(synthetic_group):
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    obs = observe_concentration(r)
    # real estate 180000 / gross 241000 ≈ 0.747 is the largest
    assert obs.kind == "concentration"
    assert 0.70 < obs.metric < 0.80


def test_observation_is_advisory_only_and_carries_no_action():
    obs = observe(_dummy_report())
    assert obs.advisory is True
    field_names = {f.name for f in dataclasses.fields(CfoObservation)}
    # the type must not model an executable action of any kind
    assert field_names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


def _dummy_report():
    from patrimoine.consolidate import ConsolidatedReport
    from patrimoine.model import AssetClass, LiquidityTier
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=100.0, gross_assets_eur=100.0, liabilities_eur=0.0,
        by_entity={"robin": 100.0}, by_asset_class={AssetClass.CASH: 100.0},
        by_liquidity={LiquidityTier.LIQUID: 100.0},
    )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Write `src/patrimoine/cfo.py`**

```python
from __future__ import annotations
from dataclasses import dataclass
from .consolidate import ConsolidatedReport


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
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Verify identity, then commit**

```bash
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -m "feat: read-only CFO observation (concentration) — advisory only, no action"
```

---

### Task 6: Loader + CLI + end-to-end + CI

**Files:**
- Create: `src/patrimoine/loader.py`, `src/patrimoine/cli.py`, `tests/fixtures/prices.yaml`, `tests/fixtures/fx.yaml`, `.github/workflows/ci.yml`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `Group` + `load` from model; `DictPriceSource`, `Money`, `StaticFx`, `CompositePriceSource` (valuation); `consolidate` (consolidate); `observe` (cfo).
- Produces:
  - `loader.load_group(path) -> Group`
  - `loader.load_prices(path) -> DictPriceSource` (YAML: `instrument: {amount, currency}`)
  - `loader.load_fx(path) -> StaticFx` (YAML: `currency: rate`)
  - `cli.main(argv: list[str] | None = None) -> int` — subcommand `consolidate --data <dir> [--offline] [--root robin]`; prints a text report + the CFO observation; writes `<data>/report.json`.

- [ ] **Step 1: Write the failing test**

`tests/test_cli.py`:
```python
import json
from pathlib import Path
from patrimoine.cli import main


def test_consolidate_end_to_end_offline(tmp_path, monkeypatch):
    # copy the synthetic fixtures into a fake data dir
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["consolidate", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0

    report = json.loads((data / "report.json").read_text(encoding="utf-8"))
    assert report["net_worth_eur"] == 151000.0
    assert report["by_entity"]["sci"] == 90000.0
    assert report["observation"]["kind"] == "concentration"
    assert report["observation"]["advisory"] is True
```

`tests/fixtures/prices.yaml`:
```yaml
BTC: {amount: 60000.0, currency: EUR}
CW8: {amount: 20.0, currency: EUR}
EUR: {amount: 1.0, currency: EUR}
AAPL: {amount: 180.0, currency: EUR}
APPT_LYON: {amount: 300000.0, currency: EUR}
```

`tests/fixtures/fx.yaml`:
```yaml
USD: 0.90
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Write `src/patrimoine/loader.py`**

```python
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
```

- [ ] **Step 4: Write `src/patrimoine/cli.py`**

```python
from __future__ import annotations
import argparse
import dataclasses
import json
from pathlib import Path
from .loader import load_group, load_prices, load_fx
from .consolidate import consolidate
from .cfo import observe


def _report_dict(report, observation) -> dict:
    return {
        "root_id": report.root_id,
        "net_worth_eur": report.net_worth_eur,
        "gross_assets_eur": report.gross_assets_eur,
        "liabilities_eur": report.liabilities_eur,
        "by_entity": report.by_entity,
        "by_asset_class": {k.value: v for k, v in report.by_asset_class.items()},
        "by_liquidity": {k.value: v for k, v in report.by_liquidity.items()},
        "observation": dataclasses.asdict(observation),
    }


def _print_text(d: dict) -> None:
    print(f"Patrimoine consolidé (root={d['root_id']}) : {d['net_worth_eur']:,.0f} EUR")
    print(f"  actifs bruts {d['gross_assets_eur']:,.0f}  |  passifs {d['liabilities_eur']:,.0f}")
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    print("  par classe :", {k: round(v) for k, v in d["by_asset_class"].items()})
    print("  observation :", d["observation"]["message"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patrimoine")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("consolidate", help="Bilan consolidé du groupe")
    c.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    c.add_argument("--root", default="robin", help="Entité racine")
    c.add_argument("--offline", action="store_true",
                   help="N'utilise que les prix manuels (aucun réseau)")
    args = parser.parse_args(argv)

    data = Path(args.data)
    group = load_group(data / "group.yaml")
    prices = load_prices(data / "prices.yaml")
    fx = load_fx(data / "fx.yaml")

    source = prices  # --offline: manual prices only. Live crypto wiring is added in a later rung.

    report = consolidate(group, args.root, source, fx)
    observation = observe(report)
    d = _report_dict(report, observation)
    (data / "report.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    _print_text(d)
    return 0
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `.venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: PASS (1 test).

- [ ] **Step 6: Write `.github/workflows/ci.yml`**

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -e ".[dev]"
      - run: ruff check src tests
      - run: pytest -v
```

- [ ] **Step 7: Run the full suite + ruff**

Run: `.venv/Scripts/python -m pytest -v && .venv/Scripts/python -m ruff check src tests`
Expected: ALL PASS, ruff clean.

- [ ] **Step 8: Verify identity, then commit**

```bash
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_cli.py tests/fixtures/prices.yaml tests/fixtures/fx.yaml .github/workflows/ci.yml
git commit -m "feat: loader + `patrimoine consolidate` CLI + end-to-end test + CI"
```

---

## Notes for the implementer

- **The subtle task is T4** (inter-co elimination). The invariant under test: the SCI is counted **once**, at the root's **effective** economic ownership (0.60), never at 100%, and there is no "participation" asset to double-count (the model forbids it — T2). If `net_worth_eur` comes out as 211000 instead of 151000, the elimination is wrong.
- **No network anywhere in tests.** The crypto adapter is injectable; the CLI e2e runs `--offline` with manual prices. Live crypto wiring (quant-marketdata) behind `CompositePriceSource([crypto, prices])` is deliberately a later rung, not this skeleton.
- **Real data never enters git.** `data/` is git-ignored; only `tests/fixtures/` (synthetic) is committed.
- **Windows note:** the venv Python is `.venv/Scripts/python` (not `bin/`).
```

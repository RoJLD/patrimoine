# Patrimoine — Impôt Latent (marche ③) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Compute the latent capital-gains tax on the consolidated positions (via a transparent, configurable rate table) and the after-tax net worth, and emit a read-only, indicative CFO tax observation.

**Architecture:** A new `tax.py` (`TaxRuleSet` + FR default rate table + `compute_latent_tax`), `observe_tax` added to `cfo.py`, `load_tax_rules` added to `loader.py`, a new `tax` subcommand in `cli.py`. Reuses marche ①'s `consolidate`/`effective_ownership`/`value_position` and ②'s patterns. Indicative, read-only — no action surface, not tax advice.

**Tech Stack:** Python 3.12, pydantic v2, PyYAML, pytest, ruff. Builds on the published `patrimoine` repo (master), marches ①+② done.

## Global Constraints

- **Identity:** every commit `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution.
- **Work in the existing `patrimoine` repo on `master`.** Do NOT modify `consolidate.py`/`model.py`/`valuation.py`/`allocation.py`; only ADD `tax.py`, and APPEND to `cfo.py`/`loader.py`/`cli.py`.
- **No network in tests** (injectable sources; offline e2e). **Real data never committed** — `data/` git-ignored, only synthetic fixtures.
- **Read-only / indicative:** `observe_tax` returns a `CfoObservation` with NO action/order/execute field; the report is INDICATIVE, not tax advice (say so in the message).
- **Rate table:** FR defaults per `(AssetClass, FiscalRegime)`, overridable via **optional** `data/tax_rules.yaml`. `Position.cost_basis` = **total EUR acquisition cost** of the line; `None` = unknown → flagged, excluded from the gain. Losses (gain<0) → tax 0 (`max(0, gain)`).
- **CI stays green:** `ruff check src tests` clean after each task; `from __future__ import annotations` + UNQUOTED return annotations.
- Verify `git config user.email` = `roblastar@live.fr` before each commit; targeted `git add` only. Do not use backticks inside `git commit -m` strings (use `-F -` heredoc for the body).

---

## Reference: interfaces this plan reuses (already in the repo)

- `patrimoine.model.AssetClass{CRYPTO,EQUITY,CASH,REAL_ESTATE,OTHER}`, `FiscalRegime{IR,IS}`, `Group` (helpers `positions_of(entity_id)`, `entities`), `Position.cost_basis: float | None`, `Entity.fiscal_regime`.
- `patrimoine.consolidate.effective_ownership(group, root_id, entity_id)`, `consolidate(...) -> ConsolidatedReport` (`.net_worth_eur`).
- `patrimoine.valuation.value_position(position, source, fx)`, `PriceSource`, `FxConverter`, `DictPriceSource`, `StaticFx`.
- `patrimoine.cfo.CfoObservation(kind, message, metric, advisory=True)`.
- `patrimoine.model.synthetic_group()` — the 3-entity fixture (Robin IR → holding IS 100% → sci IS 60%); its positions have `cost_basis=None`.
- `patrimoine.loader.load_group/load_prices/load_fx`; `cli.main` with `consolidate`+`allocate` subcommands (dispatch on `args.command`).

---

### Task 1: `tax.py` model — `TaxRuleSet` + default rate table + result types

**Files:**
- Create: `src/patrimoine/tax.py`
- Test: `tests/test_tax.py`

**Interfaces:**
- Consumes: `patrimoine.model.AssetClass`, `FiscalRegime`.
- Produces: `DEFAULT_RATES`, `TaxRuleSet(rates: dict[AssetClass, dict[FiscalRegime, float]])` with `TaxRuleSet.defaults()` and `rate(asset_class, regime) -> float`; `TaxReport(gross_value_eur, latent_gain_eur, latent_tax_eur, after_tax_net_worth_eur, by_entity, by_asset_class, unknown_cost_basis)`. (Per-position `LatentTax` from the spec is deferred — the aggregate `TaxReport` is what ③ needs; add it only when a per-position breakdown is required.)

- [ ] **Step 1: Write the failing tests**

`tests/test_tax.py`:
```python
import pytest
from patrimoine.model import AssetClass, FiscalRegime
from patrimoine.tax import TaxRuleSet


def test_defaults_have_fr_rates():
    r = TaxRuleSet.defaults()
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.30)
    assert r.rate(AssetClass.EQUITY, FiscalRegime.IS) == pytest.approx(0.25)
    assert r.rate(AssetClass.REAL_ESTATE, FiscalRegime.IR) == pytest.approx(0.362)
    assert r.rate(AssetClass.CASH, FiscalRegime.IR) == pytest.approx(0.0)


def test_rate_fallback_is_zero_for_unknown():
    r = TaxRuleSet(rates={})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.0


def test_override_rate():
    r = TaxRuleSet(rates={AssetClass.CRYPTO: {FiscalRegime.IR: 0.10}})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.10)
```

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_tax.py -v`
Expected: FAIL (ImportError).

- [ ] **Step 3: Write `src/patrimoine/tax.py`**

```python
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
```

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_tax.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/tax.py tests/test_tax.py
git commit -m "feat: tax model (TaxRuleSet + FR default rate table + result types)"
```

---

### Task 2: `compute_latent_tax` — the tax math

**Files:**
- Modify: `src/patrimoine/tax.py` (append `compute_latent_tax`)
- Test: `tests/test_tax.py` (append)

**Interfaces:**
- Consumes: `Group`, `AssetClass`, `FiscalRegime` (model); `effective_ownership` (consolidate); `value_position`, `PriceSource`, `FxConverter` (valuation); `TaxRuleSet`, `TaxReport`.
- Produces: `compute_latent_tax(group, root_id, source, fx, rules, net_worth_eur) -> TaxReport`.

- [ ] **Step 1: Write the failing tests (append to `tests/test_tax.py`)**

```python
from patrimoine.model import synthetic_group
from patrimoine.valuation import DictPriceSource, Money, StaticFx
from patrimoine.consolidate import consolidate
from patrimoine.tax import compute_latent_tax


PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})
COSTS = {"BTC": 20000.0, "CW8": 1500.0, "EUR": 20000.0, "AAPL": 6000.0, "APPT_LYON": 250000.0}


def _taxed_group():
    g = synthetic_group()
    for p in g.positions:
        p.cost_basis = COSTS[p.instrument]
    return g


def test_latent_tax_known_numbers():
    g = _taxed_group()
    net = consolidate(g, "robin", PRICES, FX).net_worth_eur   # 151000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, net)
    # BTC 10000*.30=3000 ; CW8 500*.30=150 ; cash 0 ; AAPL 3000*.25=750 ; APPT 50000*.25=12500*0.6=7500
    assert t.latent_tax_eur == pytest.approx(11400.0)
    assert t.after_tax_net_worth_eur == pytest.approx(139600.0)
    assert t.by_entity["sci"] == pytest.approx(7500.0)
    assert t.unknown_cost_basis == []


def test_missing_cost_basis_is_flagged_not_taxed():
    g = _taxed_group()
    g.positions[0].cost_basis = None   # BTC
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, 151000.0)
    assert "BTC" in t.unknown_cost_basis
    # BTC's 3000 tax is now excluded -> 11400 - 3000 = 8400
    assert t.latent_tax_eur == pytest.approx(8400.0)


def test_loss_gives_zero_tax():
    g = _taxed_group()
    g.positions[0].cost_basis = 50000.0   # BTC value 30000 -> loss -20000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, 151000.0)
    # BTC contributes 0 tax (loss); total = 11400 - 3000 = 8400
    assert t.latent_tax_eur == pytest.approx(8400.0)
    assert t.latent_gain_eur == pytest.approx(43500.0 - 30000.0)  # BTC gain now -20000 vs +10000
```

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_tax.py -v`
Expected: FAIL (`compute_latent_tax` not defined).

- [ ] **Step 3: Append `compute_latent_tax` to `src/patrimoine/tax.py`**

Merge these imports into the top block (ruff-sorted):
```python
from .consolidate import effective_ownership
from .model import Group
from .valuation import FxConverter, PriceSource, value_position
```
Then append:
```python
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
```

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_tax.py -v`
Expected: PASS (6 tests total).

- [ ] **Step 5: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/tax.py tests/test_tax.py
git commit -m "feat: compute_latent_tax (per-position gain x rate, weighted, after-tax net worth)"
```

---

### Task 3: `observe_tax` — read-only, indicative CFO observation

**Files:**
- Modify: `src/patrimoine/cfo.py` (append `observe_tax`)
- Test: `tests/test_cfo.py` (append)

**Interfaces:**
- Consumes: `patrimoine.tax.TaxReport`, `patrimoine.cfo.CfoObservation`.
- Produces: `observe_tax(tax: TaxReport) -> CfoObservation` (kind="tax", advisory-only).

- [ ] **Step 1: Write the failing tests (append to `tests/test_cfo.py`)**

```python
import dataclasses
from patrimoine.tax import TaxReport
from patrimoine.cfo import CfoObservation, observe_tax


def _tax_report(unknown=None):
    return TaxReport(
        gross_value_eur=241000.0, latent_gain_eur=43500.0, latent_tax_eur=11400.0,
        after_tax_net_worth_eur=139600.0, by_entity={"robin": 3150.0},
        by_asset_class={}, unknown_cost_basis=unknown or [],
    )


def test_observe_tax_reports_latent_tax_and_after_tax():
    obs = observe_tax(_tax_report())
    assert obs.kind == "tax"
    assert obs.metric == pytest.approx(11400.0)
    assert "139" in obs.message  # after-tax net worth appears
    assert "conseil fiscal" in obs.message  # indicative disclaimer


def test_observe_tax_notes_unknown_positions():
    obs = observe_tax(_tax_report(unknown=["APPT_LYON"]))
    assert "1" in obs.message


def test_observe_tax_is_advisory_only():
    obs = observe_tax(_tax_report())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))
```

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: FAIL (`observe_tax` not defined).

- [ ] **Step 3: Append `observe_tax` to `src/patrimoine/cfo.py`**

Merge the import (ruff-sorted): `from .tax import TaxReport`. Then append:
```python
def observe_tax(tax: TaxReport) -> CfoObservation:
    message = (
        f"Impôt latent indicatif ~{tax.latent_tax_eur:,.0f} € → "
        f"net après impôt ~{tax.after_tax_net_worth_eur:,.0f} € "
        f"(indicatif, pas un conseil fiscal)."
    )
    if tax.unknown_cost_basis:
        message += f" {len(tax.unknown_cost_basis)} position(s) sans prix d'acquisition, exclue(s)."
    return CfoObservation(kind="tax", message=message, metric=tax.latent_tax_eur)
```
(No import cycle: `tax` imports consolidate/valuation/model; `cfo` importing `tax` is one-directional.)

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: PASS (all cfo tests incl. the 3 new).

- [ ] **Step 5: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -m "feat: read-only indicative CFO tax observation (latent tax + after-tax net worth)"
```

---

### Task 4: `load_tax_rules` + `tax` CLI + end-to-end (+ enrich the fixture)

**Files:**
- Modify: `src/patrimoine/loader.py` (append `load_tax_rules`)
- Modify: `src/patrimoine/cli.py` (add the `tax` subcommand)
- Modify: `tests/fixtures/group.yaml` (add `cost_basis` to each position)
- Create: `tests/fixtures/tax_rules.yaml` (an override, for the load test)
- Test: `tests/test_loader_tax.py` (new, for load_tax_rules) + `tests/test_cli.py` (append the tax e2e)

**Interfaces:**
- Consumes: `load_group/load_prices/load_fx` (loader), `TaxRuleSet` (tax), `AssetClass`/`FiscalRegime` (model), `consolidate` (consolidate), `compute_latent_tax` (tax), `observe_tax` (cfo).
- Produces: `loader.load_tax_rules(path) -> TaxRuleSet`; the `tax` CLI subcommand writing `tax.json`.

- [ ] **Step 1: Enrich `tests/fixtures/group.yaml`** — add `cost_basis` to each position (additive; marches ①/② ignore it). Replace the `positions:` block with:
```yaml
positions:
  - {account_id: robin_crypto, instrument: BTC,       quantity: 0.5,     asset_class: crypto,      cost_basis: 20000.0}
  - {account_id: robin_pea,    instrument: CW8,       quantity: 100.0,   asset_class: equity,      cost_basis: 1500.0}
  - {account_id: robin_bank,   instrument: EUR,       quantity: 20000.0, asset_class: cash,        cost_basis: 20000.0}
  - {account_id: holding_cto,  instrument: AAPL,      quantity: 50.0,    asset_class: equity,      cost_basis: 6000.0}
  - {account_id: sci_immo,     instrument: APPT_LYON, quantity: 1.0,     asset_class: real_estate, cost_basis: 250000.0}
```
Then run the FULL suite: `.venv/Scripts/python -m pytest -q` — the marche ①/② e2e (`test_consolidate_end_to_end_offline`, `test_allocate_end_to_end_offline`) MUST still pass (they ignore `cost_basis`).

- [ ] **Step 2: Write the failing tests**

`tests/test_loader_tax.py`:
```python
from pathlib import Path
from patrimoine.model import AssetClass, FiscalRegime
from patrimoine.loader import load_tax_rules


def test_missing_file_returns_defaults(tmp_path):
    r = load_tax_rules(tmp_path / "nope.yaml")
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.30


def test_override_file_overlays_defaults():
    fixtures = Path(__file__).parent / "fixtures"
    r = load_tax_rules(fixtures / "tax_rules.yaml")
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.10   # overridden
    assert r.rate(AssetClass.EQUITY, FiscalRegime.IS) == 0.25   # default preserved
```

Append to `tests/test_cli.py`:
```python
def test_tax_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["tax", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0

    d = json.loads((data / "tax.json").read_text(encoding="utf-8"))
    assert d["latent_tax_eur"] == 11400.0
    assert d["after_tax_net_worth_eur"] == 139600.0
    assert d["observation"]["kind"] == "tax"
    assert d["observation"]["advisory"] is True
```

`tests/fixtures/tax_rules.yaml`:
```yaml
crypto: {IR: 0.10}
```

- [ ] **Step 3: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_loader_tax.py tests/test_cli.py -v`
Expected: FAIL (`load_tax_rules` / `tax` subcommand missing).

- [ ] **Step 4: Append `load_tax_rules` to `src/patrimoine/loader.py`**

Merge imports (ruff-sorted): add `from .tax import TaxRuleSet` and `FiscalRegime` to the existing model import (`AssetClass` is likely already imported for `load_target`; add `FiscalRegime`). Then append:
```python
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
```

- [ ] **Step 5: Add the `tax` subcommand in `src/patrimoine/cli.py`**

Merge imports (ruff-sorted): `from .tax import compute_latent_tax`, extend `from .cfo import ...` with `observe_tax`, extend `from .loader import ...` with `load_tax_rules`.

Add helpers near `_drift_dict`:
```python
def _tax_dict(tax, observation) -> dict:
    return {
        "gross_value_eur": tax.gross_value_eur,
        "latent_gain_eur": tax.latent_gain_eur,
        "latent_tax_eur": tax.latent_tax_eur,
        "after_tax_net_worth_eur": tax.after_tax_net_worth_eur,
        "by_entity": tax.by_entity,
        "by_asset_class": {k.value: v for k, v in tax.by_asset_class.items()},
        "unknown_cost_basis": tax.unknown_cost_basis,
        "observation": dataclasses.asdict(observation),
    }


def _print_tax(d: dict) -> None:
    print(f"Impôt latent indicatif : {d['latent_tax_eur']:,.0f} EUR  "
          f"(net après impôt {d['after_tax_net_worth_eur']:,.0f} EUR)")
    print("  par entité :", {k: round(v) for k, v in d["by_entity"].items()})
    if d["unknown_cost_basis"]:
        print("  sans prix d'acquisition (exclues) :", d["unknown_cost_basis"])
    print("  observation :", d["observation"]["message"])
```

Register the subparser next to `consolidate`/`allocate`:
```python
    x = sub.add_parser("tax", help="Impôt latent indicatif sur le consolidé")
    x.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    x.add_argument("--root", default="robin", help="Entité racine")
    x.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
```

Add the branch in `main` (alongside the `consolidate`/`allocate` branches):
```python
    if args.command == "tax":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = prices  # --offline: manual prices only
        report = consolidate(group, args.root, source, fx)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        observation = observe_tax(tax)
        d = _tax_dict(tax, observation)
        (data / "tax.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_tax(d)
        return 0
```

- [ ] **Step 6: Run the tax tests + the full suite**

Run: `.venv/Scripts/python -m pytest -v`
Expected: ALL PASS (new tax e2e + load_tax_rules + the unchanged consolidate/allocate e2e).

- [ ] **Step 7: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_loader_tax.py tests/test_cli.py tests/fixtures/group.yaml tests/fixtures/tax_rules.yaml
git commit -m "feat: load_tax_rules + tax CLI subcommand + end-to-end (fixture gains cost_basis)"
```

---

## Notes for the implementer

- **Trust these numbers:** latent tax 11400 (BTC 3000 + CW8 150 + AAPL 750 + APPT 7500, cash 0), after-tax net worth 139600 (= 151000 − 11400), sci's weighted tax 7500 (12500 × 0.60).
- **`consolidate.py`/`model.py`/`valuation.py`/`allocation.py` must not change.** Only `tax.py` (new), `cfo.py`/`loader.py`/`cli.py` (append), and the two fixture files.
- **The fixture `cost_basis` change is additive** — marches ①/② read `group.yaml` but ignore `cost_basis`, so their e2e stay green; Step 1/Step 6 both re-run the full suite to confirm.
- **Read-only / indicative:** `observe_tax` must not gain any action surface; the message says "indicatif, pas un conseil fiscal".
- **Windows:** venv Python is `.venv/Scripts/python`.
```

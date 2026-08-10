# Patrimoine — Allocation Cible + Dérive (marche ②) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an allocation layer that compares the consolidated actual asset allocation to a declared target, reports the per-class drift (percentage points + euro deltas that sum to zero), and emits a read-only CFO rebalancing observation.

**Architecture:** A new `allocation.py` (typed `TargetAllocation` + drift types + `compute_drift`), a `observe_drift` added to the existing `cfo.py`, a `load_target` added to `loader.py`, and a new `allocate` subcommand in `cli.py`. Everything reuses marche ①'s `consolidate` / `ConsolidatedReport` / `CfoObservation` unchanged. Read-only throughout — no action/order surface.

**Tech Stack:** Python 3.12, pydantic v2, PyYAML, pytest, ruff. Builds on the existing published `patrimoine` repo (master).

## Global Constraints

- **Identity:** every commit as `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution (no `Co-Authored-By`, no "Generated with", no Claude/AI mention).
- **Work in the existing `patrimoine` repo on `master`** (`c:/Users/rdenis/VScode/patrimoine`); marche ① is done — reuse it, do not modify `consolidate.py` / `model.py` / `valuation.py`.
- **No network in tests:** reuse ①'s injectable sources + fixtures; tests use canned data only.
- **Real data never committed:** positions AND the target live under git-ignored `data/`; the repo ships only synthetic fixtures in `tests/fixtures/`.
- **Read-only CFO:** `observe_drift` returns a `CfoObservation` with NO action/order/execute field (invariants 5 & 11).
- **Typed pydantic.** Base d'allocation = **gross assets** (`report.gross_assets_eur` / `report.by_asset_class`). `delta_eur` across classes **sums to 0**. Classes = **union(target ∪ actual)**. `TargetAllocation` weights validated fail-loud (each ∈ [0, 1] and Σ ≈ 1.0, tol 1e-6).
- **CI stays green:** run `ruff check src tests` after each task; keep it clean. Use `from __future__ import annotations` and UNQUOTED return annotations (avoid the UP037 nit).
- **Branch/commit discipline:** verify `git config user.email` = `roblastar@live.fr` before each commit; targeted `git add <paths>` only.

---

## Reference: marche ① interfaces this plan reuses (already in the repo)

- `patrimoine.model.AssetClass` — `str, Enum` members `CRYPTO, EQUITY, CASH, REAL_ESTATE, OTHER`.
- `patrimoine.consolidate.ConsolidatedReport(root_id, net_worth_eur, gross_assets_eur, liabilities_eur, by_entity: dict[str,float], by_asset_class: dict[AssetClass,float], by_liquidity)` and `consolidate(group, root_id, source, fx) -> ConsolidatedReport`.
- `patrimoine.cfo.CfoObservation(kind: str, message: str, metric: float, advisory: bool = True)` (frozen dataclass, no action field) and `observe(report)`.
- `patrimoine.loader.load_group/load_prices/load_fx`; `patrimoine.cli.main(argv=None)->int` with the `consolidate` subcommand.
- **The synthetic consolidated report** (from ①'s fixtures) has `gross_assets_eur = 241000` and `by_asset_class = {CRYPTO: 30000, EQUITY: 11000, CASH: 20000, REAL_ESTATE: 180000}` — used for the drift test numbers below.

---

### Task 1: Allocation model — `TargetAllocation` + drift types

**Files:**
- Create: `src/patrimoine/allocation.py`
- Create: `tests/fixtures/target.yaml`
- Test: `tests/test_allocation.py`

**Interfaces:**
- Consumes: `patrimoine.model.AssetClass`.
- Produces: `TargetAllocation(weights: dict[AssetClass, float])` (validates each weight ∈ [0,1], Σ ≈ 1.0), `ClassDrift(asset_class, actual_weight, target_weight, drift_pp, delta_eur)` (frozen), `DriftReport(base_eur, drifts: list[ClassDrift])`.

- [ ] **Step 1: Write the failing tests**

`tests/test_allocation.py`:
```python
import pytest
from patrimoine.model import AssetClass
from patrimoine.allocation import TargetAllocation


def test_valid_target_allocation():
    t = TargetAllocation(weights={
        AssetClass.EQUITY: 0.40, AssetClass.CRYPTO: 0.30,
        AssetClass.CASH: 0.10, AssetClass.REAL_ESTATE: 0.20,
    })
    assert t.weights[AssetClass.EQUITY] == 0.40


def test_weights_must_sum_to_one():
    with pytest.raises(ValueError):
        TargetAllocation(weights={AssetClass.EQUITY: 0.5, AssetClass.CASH: 0.4})


def test_weight_out_of_range_rejected():
    with pytest.raises(ValueError):
        TargetAllocation(weights={AssetClass.EQUITY: 1.2, AssetClass.CASH: -0.2})
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_allocation.py -v`
Expected: FAIL (ImportError — `patrimoine.allocation` not found).

- [ ] **Step 3: Write `src/patrimoine/allocation.py`**

```python
from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, model_validator

from .model import AssetClass

_WEIGHT_SUM_TOL = 1e-6


class TargetAllocation(BaseModel):
    weights: dict[AssetClass, float]

    @model_validator(mode="after")
    def _validate_weights(self) -> TargetAllocation:
        for cls, w in self.weights.items():
            if not 0.0 <= w <= 1.0:
                raise ValueError(f"target weight for {cls.value} must be in [0, 1], got {w}")
        total = sum(self.weights.values())
        if abs(total - 1.0) > _WEIGHT_SUM_TOL:
            raise ValueError(f"target weights must sum to 1.0, got {total}")
        return self


@dataclass(frozen=True)
class ClassDrift:
    asset_class: AssetClass
    actual_weight: float
    target_weight: float
    drift_pp: float
    delta_eur: float


@dataclass
class DriftReport:
    base_eur: float
    drifts: list[ClassDrift]
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_allocation.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Write the fixture `tests/fixtures/target.yaml`**

```yaml
equity: 0.40
crypto: 0.30
cash: 0.10
real_estate: 0.20
```

- [ ] **Step 6: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (expected: clean). Then:
```bash
git add src/patrimoine/allocation.py tests/test_allocation.py tests/fixtures/target.yaml
git commit -m "feat: allocation model (TargetAllocation + drift types)"
```

---

### Task 2: `compute_drift` — the drift math

**Files:**
- Modify: `src/patrimoine/allocation.py` (append `compute_drift`)
- Test: `tests/test_allocation.py` (append)

**Interfaces:**
- Consumes: `patrimoine.consolidate.ConsolidatedReport`, `TargetAllocation`, `DriftReport`, `ClassDrift`, `AssetClass`.
- Produces: `compute_drift(report: ConsolidatedReport, target: TargetAllocation) -> DriftReport`.

- [ ] **Step 1: Write the failing tests (append to `tests/test_allocation.py`)**

```python
from patrimoine.consolidate import ConsolidatedReport
from patrimoine.allocation import compute_drift


def _synthetic_report():
    # mirrors marche ①'s consolidated synthetic group: gross 241000
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=151000.0, gross_assets_eur=241000.0,
        liabilities_eur=90000.0, by_entity={},
        by_asset_class={
            AssetClass.CRYPTO: 30000.0, AssetClass.EQUITY: 11000.0,
            AssetClass.CASH: 20000.0, AssetClass.REAL_ESTATE: 180000.0,
        },
        by_liquidity={},
    )


def _target():
    return TargetAllocation(weights={
        AssetClass.EQUITY: 0.40, AssetClass.CRYPTO: 0.30,
        AssetClass.CASH: 0.10, AssetClass.REAL_ESTATE: 0.20,
    })


def test_compute_drift_known_numbers():
    d = compute_drift(_synthetic_report(), _target())
    by_class = {cd.asset_class: cd for cd in d.drifts}
    assert d.base_eur == pytest.approx(241000.0)
    # euro deltas: what to add(+)/trim(-) to reach target
    assert by_class[AssetClass.CRYPTO].delta_eur == pytest.approx(42300.0)
    assert by_class[AssetClass.EQUITY].delta_eur == pytest.approx(85400.0)
    assert by_class[AssetClass.CASH].delta_eur == pytest.approx(4100.0)
    assert by_class[AssetClass.REAL_ESTATE].delta_eur == pytest.approx(-131800.0)
    assert by_class[AssetClass.REAL_ESTATE].drift_pp == pytest.approx(54.68879668, abs=1e-4)


def test_deltas_sum_to_zero():
    d = compute_drift(_synthetic_report(), _target())
    assert sum(cd.delta_eur for cd in d.drifts) == pytest.approx(0.0, abs=1e-6)


def test_drifts_sorted_by_absolute_drift_desc():
    d = compute_drift(_synthetic_report(), _target())
    # real_estate (54.7pp) is the largest absolute drift
    assert d.drifts[0].asset_class == AssetClass.REAL_ESTATE


def test_zero_base_returns_empty_report():
    empty = ConsolidatedReport(
        root_id="robin", net_worth_eur=0.0, gross_assets_eur=0.0, liabilities_eur=0.0,
        by_entity={}, by_asset_class={}, by_liquidity={},
    )
    d = compute_drift(empty, _target())
    assert d.base_eur == 0.0 and d.drifts == []
```

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_allocation.py -v`
Expected: FAIL (`compute_drift` not defined).

- [ ] **Step 3: Append `compute_drift` to `src/patrimoine/allocation.py`**

Add these imports at the top (merge into the existing import block, keep it ruff-sorted):
```python
from .consolidate import ConsolidatedReport
```
Then append:
```python
def compute_drift(report: ConsolidatedReport, target: TargetAllocation) -> DriftReport:
    base = report.gross_assets_eur
    if base <= 0.0:
        return DriftReport(base_eur=0.0, drifts=[])
    classes = set(target.weights) | set(report.by_asset_class)
    drifts: list[ClassDrift] = []
    for cls in classes:
        actual_value = report.by_asset_class.get(cls, 0.0)
        actual_w = actual_value / base
        target_w = target.weights.get(cls, 0.0)
        drifts.append(
            ClassDrift(
                asset_class=cls,
                actual_weight=actual_w,
                target_weight=target_w,
                drift_pp=(actual_w - target_w) * 100.0,
                delta_eur=(target_w - actual_w) * base,
            )
        )
    drifts.sort(key=lambda d: abs(d.drift_pp), reverse=True)
    return DriftReport(base_eur=base, drifts=drifts)
```

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_allocation.py -v`
Expected: PASS (7 tests total in the file).

- [ ] **Step 5: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/allocation.py tests/test_allocation.py
git commit -m "feat: compute_drift (actual vs target allocation, euro deltas sum to zero)"
```

---

### Task 3: `observe_drift` — read-only CFO drift observation

**Files:**
- Modify: `src/patrimoine/cfo.py` (append `observe_drift`)
- Test: `tests/test_cfo.py` (append)

**Interfaces:**
- Consumes: `patrimoine.allocation.DriftReport`, `patrimoine.cfo.CfoObservation`.
- Produces: `observe_drift(drift: DriftReport) -> CfoObservation` (kind="drift", advisory-only).

- [ ] **Step 1: Write the failing tests (append to `tests/test_cfo.py`)**

```python
import dataclasses
from patrimoine.model import AssetClass
from patrimoine.allocation import ClassDrift, DriftReport
from patrimoine.cfo import CfoObservation, observe_drift


def _drift_report():
    return DriftReport(base_eur=241000.0, drifts=[
        ClassDrift(AssetClass.REAL_ESTATE, 0.7469, 0.20, 54.69, -131800.0),
        ClassDrift(AssetClass.EQUITY, 0.0456, 0.40, -35.44, 85400.0),
    ])


def test_observe_drift_reports_largest_drift():
    obs = observe_drift(_drift_report())
    assert obs.kind == "drift"
    assert "real_estate" in obs.message
    assert obs.metric == pytest.approx(54.69)


def test_observe_drift_is_advisory_only():
    obs = observe_drift(_drift_report())
    assert obs.advisory is True
    field_names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert field_names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


def test_observe_drift_empty_report():
    obs = observe_drift(DriftReport(base_eur=0.0, drifts=[]))
    assert obs.kind == "drift" and obs.metric == 0.0
```
(Note: `pytest` is already imported at the top of `tests/test_cfo.py` from marche ①.)

- [ ] **Step 2: Run to verify they fail**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: FAIL (`observe_drift` not defined).

- [ ] **Step 3: Append `observe_drift` to `src/patrimoine/cfo.py`**

Add the import (merge into the existing import block, keep ruff-sorted):
```python
from .allocation import DriftReport
```
Then append:
```python
def observe_drift(drift: DriftReport) -> CfoObservation:
    if not drift.drifts:
        return CfoObservation(kind="drift", message="Aucune allocation à comparer.", metric=0.0)
    top = drift.drifts[0]  # already sorted by |drift_pp| desc
    direction = "surpondéré" if top.drift_pp > 0 else "sous-pondéré"
    verb = "à alléger" if top.delta_eur < 0 else "à renforcer"
    return CfoObservation(
        kind="drift",
        message=(
            f"Dérive max : {top.asset_class.value} {direction} {top.drift_pp:+.1f}pp → "
            f"{top.delta_eur:+,.0f} € {verb} (observation, aucune action)."
        ),
        metric=abs(top.drift_pp),
    )
```

- [ ] **Step 4: Run to verify they pass**

Run: `.venv/Scripts/python -m pytest tests/test_cfo.py -v`
Expected: PASS (all cfo tests, including the 3 new ones).

- [ ] **Step 5: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -m "feat: read-only CFO drift observation (largest-drift rebalancing hint)"
```

---

### Task 4: `load_target` + `allocate` CLI + end-to-end

**Files:**
- Modify: `src/patrimoine/loader.py` (append `load_target`)
- Modify: `src/patrimoine/cli.py` (add the `allocate` subcommand; refactor `main` to dispatch on the command)
- Test: `tests/test_cli.py` (append the allocate e2e)

**Interfaces:**
- Consumes: `load_group/load_prices/load_fx` (loader), `TargetAllocation` (allocation), `AssetClass` (model), `consolidate` (consolidate), `compute_drift` (allocation), `observe_drift` (cfo).
- Produces: `loader.load_target(path) -> TargetAllocation`; `cli` `allocate` subcommand writing `drift.json`.

- [ ] **Step 1: Write the failing test (append to `tests/test_cli.py`)**

```python
def test_allocate_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")

    rc = main(["allocate", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0

    d = json.loads((data / "drift.json").read_text(encoding="utf-8"))
    assert d["base_eur"] == 241000.0
    assert sum(cd["delta_eur"] for cd in d["drifts"]) == pytest.approx(0.0, abs=1e-6)
    assert d["drifts"][0]["asset_class"] == "real_estate"   # largest drift first
    assert d["observation"]["kind"] == "drift"
    assert d["observation"]["advisory"] is True
```
(`Path`, `json`, `pytest`, `main` are already imported at the top of `tests/test_cli.py` from marche ①.)

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/Scripts/python -m pytest tests/test_cli.py -v`
Expected: FAIL (`allocate` is not a valid subcommand → SystemExit/argparse error, or KeyError).

- [ ] **Step 3: Append `load_target` to `src/patrimoine/loader.py`**

Merge the imports into the existing block (keep ruff-sorted): add `from .allocation import TargetAllocation` and `from .model import AssetClass` (model may already be imported for `Group`; add `AssetClass` to that import). Then append:
```python
def load_target(path: str | Path) -> TargetAllocation:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return TargetAllocation(weights={AssetClass(k): float(v) for k, v in raw.items()})
```

- [ ] **Step 4: Add the `allocate` subcommand in `src/patrimoine/cli.py`**

Merge imports (ruff-sorted): add `from .allocation import compute_drift`, `from .cfo import observe_drift` (the `observe` import from cfo may already exist — extend it to `from .cfo import observe, observe_drift`), and `from .loader import ... , load_target` (extend the existing loader import).

Add a helper near `_report_dict`:
```python
def _drift_dict(drift, observation) -> dict:
    return {
        "base_eur": drift.base_eur,
        "drifts": [
            {
                "asset_class": d.asset_class.value,
                "actual_weight": d.actual_weight,
                "target_weight": d.target_weight,
                "drift_pp": d.drift_pp,
                "delta_eur": d.delta_eur,
            }
            for d in drift.drifts
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_drift(d: dict) -> None:
    print(f"Dérive d'allocation (base actifs bruts {d['base_eur']:,.0f} EUR) :")
    for cd in d["drifts"]:
        print(f"  {cd['asset_class']:<12} réel {cd['actual_weight']:6.1%}  "
              f"cible {cd['target_weight']:6.1%}  dérive {cd['drift_pp']:+5.1f}pp  "
              f"→ {cd['delta_eur']:+,.0f} €")
    print("  observation :", d["observation"]["message"])
```

In `main`, after `args = parser.parse_args(argv)`, refactor so the existing consolidate body runs only for `args.command == "consolidate"`, and add the allocate branch. The consolidate branch keeps its exact current behavior. The allocate branch:
```python
    if args.command == "consolidate":
        # ... existing consolidate body unchanged ...
        return 0

    if args.command == "allocate":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")
        target = load_target(data / "target.yaml")
        source = prices  # --offline: manual prices only (live wiring is a later rung)
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        observation = observe_drift(drift)
        d = _drift_dict(drift, observation)
        (data / "drift.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_drift(d)
        return 0

    return 0
```
And register the subparser next to the `consolidate` one:
```python
    a = sub.add_parser("allocate", help="Dérive d'allocation vs une cible déclarée")
    a.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    a.add_argument("--root", default="robin", help="Entité racine")
    a.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
```

- [ ] **Step 5: Run the allocate e2e + the full suite**

Run: `.venv/Scripts/python -m pytest -v`
Expected: ALL PASS (the new allocate e2e AND the unchanged consolidate e2e).

- [ ] **Step 6: Ruff + commit**

Run: `.venv/Scripts/python -m ruff check src tests` (clean). Then:
```bash
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_cli.py
git commit -m "feat: load_target + `patrimoine allocate` CLI (drift report) + end-to-end"
```

---

## Notes for the implementer

- **`consolidate.py` / `model.py` / `valuation.py` are marche ① and must not change.** Only `allocation.py` (new), `cfo.py` (append `observe_drift`), `loader.py` (append `load_target`), `cli.py` (add `allocate` + command dispatch) are touched.
- **The existing `consolidate` e2e (`test_cli.py`) must keep passing** after the `main` refactor — its behavior is identical, only wrapped in `if args.command == "consolidate"`.
- **Drift numbers to trust:** base 241000; euro deltas crypto +42300, equity +85400, cash +4100, real_estate −131800 (sum 0); largest absolute drift = real_estate (+54.7pp, over-weighted).
- **No network, no real data:** the e2e uses `tmp_path` + committed synthetic fixtures; `data/` stays git-ignored.
- **Windows:** venv Python is `.venv/Scripts/python`.
```

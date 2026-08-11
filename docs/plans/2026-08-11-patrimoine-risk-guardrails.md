# Patrimoine — Garde-fous de risque (sous-marche ②-risk) Implementation Plan

> **For agentic workers:** implement task-by-task, TDD, commit after each task. Steps use `- [ ]`.

**Goal:** Check the consolidated allocation against declared risk limits (per-class max weights + a min-liquidity floor) and surface breaches via a read-only indicative CFO observation.

**Architecture:** New `risk.py` (LimitSet + LimitCheck + RiskReport + compute_risk), `observe_risk` in cfo.py, `load_limits` in loader.py, a `risk` CLI subcommand. Reuses the socle; read-only; offline; no network in tests.

## Global Constraints

- Identity `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution; no backticks inside `git commit -m` (use `-F -` heredoc).
- Work in `c:/Users/rdenis/VScode/patrimoine` (master). pytest/ruff via `.venv/Scripts/python -m ...`.
- Do NOT modify model.py/valuation.py/consolidate.py/allocation.py/tax.py. Only ADD risk.py, and APPEND to cfo.py/loader.py/cli.py (+ tests).
- `from __future__ import annotations`, UNQUOTED return annotations (avoid ruff UP037); ruff clean after each task.
- Read-only: observe_risk reuses CfoObservation, NO action field. No network in tests. Real limits in git-ignored data/; only synthetic fixtures committed.
- **Pinned numbers** (synthetic group, gross 241000; weights crypto 12.4% / equity 4.6% / cash 8.3% / real_estate 74.7%; LIQUID=61000→25.3%): with limits `class_max {crypto:0.30, real_estate:0.50}` + `min_liquidity:0.15` → **real_estate BREACHED** (actual 74.7% > 50%, overage_pp ≈ **24.6888**, headroom_eur = (0.50−0.746888)*241000 = **−59500**); crypto OK (headroom +42300); liquidity OK (25.3% > 15%, headroom +24850). checks sorted by overage_pp desc → real_estate first; breaches = [real_estate].

---

### Task 1: `risk.py` model + compute_risk

**Files:** Create `src/patrimoine/risk.py`; Test `tests/test_risk.py`.

- [ ] **Write failing tests** `tests/test_risk.py`:
```python
import pytest
from patrimoine.model import AssetClass, LiquidityTier
from patrimoine.consolidate import ConsolidatedReport
from patrimoine.risk import LimitSet, LimitKind, compute_risk


def _report():
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=151000.0, gross_assets_eur=241000.0, liabilities_eur=90000.0,
        by_entity={}, by_asset_class={AssetClass.CRYPTO: 30000.0, AssetClass.EQUITY: 11000.0,
                                      AssetClass.CASH: 20000.0, AssetClass.REAL_ESTATE: 180000.0},
        by_liquidity={LiquidityTier.LIQUID: 61000.0, LiquidityTier.ILLIQUID: 180000.0},
    )


def test_limitset_rejects_out_of_range():
    with pytest.raises(ValueError):
        LimitSet(class_max={AssetClass.CRYPTO: 1.5})
    with pytest.raises(ValueError):
        LimitSet(min_liquidity=1.2)


def test_compute_risk_flags_real_estate_breach():
    limits = LimitSet(class_max={AssetClass.CRYPTO: 0.30, AssetClass.REAL_ESTATE: 0.50}, min_liquidity=0.15)
    r = compute_risk(_report(), limits)
    by_label = {c.label: c for c in r.checks}
    assert by_label["real_estate"].breached is True
    assert by_label["real_estate"].overage_pp == pytest.approx(24.6888, abs=1e-3)
    assert by_label["real_estate"].headroom_eur == pytest.approx(-59500.0)
    assert by_label["crypto"].breached is False
    assert by_label["liquidité"].breached is False           # 25.3% > 15%
    assert [c.label for c in r.breaches] == ["real_estate"]
    assert r.checks[0].label == "real_estate"                 # sorted by overage desc


def test_min_liquidity_breach():
    limits = LimitSet(min_liquidity=0.40)                     # 25.3% < 40% -> breach
    r = compute_risk(_report(), limits)
    assert r.breaches[0].kind == LimitKind.MIN_LIQUIDITY


def test_zero_base_is_empty():
    empty = ConsolidatedReport(root_id="robin", net_worth_eur=0.0, gross_assets_eur=0.0,
                               liabilities_eur=0.0, by_entity={}, by_asset_class={}, by_liquidity={})
    r = compute_risk(empty, LimitSet(class_max={AssetClass.CRYPTO: 0.3}))
    assert r.base_eur == 0.0 and r.checks == []
```

- [ ] **Write `src/patrimoine/risk.py`:**
```python
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel, model_validator

from .consolidate import ConsolidatedReport
from .model import AssetClass, LiquidityTier

_TOL = 1e-9


class LimitKind(str, Enum):
    CLASS_MAX = "class_max"
    MIN_LIQUIDITY = "min_liquidity"


class LimitSet(BaseModel):
    class_max: dict[AssetClass, float] = {}
    min_liquidity: float = 0.0

    @model_validator(mode="after")
    def _validate(self) -> LimitSet:
        for cls, w in self.class_max.items():
            if not 0.0 <= w <= 1.0:
                raise ValueError(f"class_max[{cls.value}] must be in [0, 1], got {w}")
        if not 0.0 <= self.min_liquidity <= 1.0:
            raise ValueError(f"min_liquidity must be in [0, 1], got {self.min_liquidity}")
        return self


@dataclass(frozen=True)
class LimitCheck:
    kind: LimitKind
    label: str
    limit: float
    actual: float
    headroom_eur: float
    overage_pp: float
    breached: bool


@dataclass
class RiskReport:
    base_eur: float
    checks: list[LimitCheck]

    @property
    def breaches(self) -> list[LimitCheck]:
        return [c for c in self.checks if c.breached]


def compute_risk(report: ConsolidatedReport, limits: LimitSet) -> RiskReport:
    base = report.gross_assets_eur
    if base <= 0.0:
        return RiskReport(base_eur=0.0, checks=[])
    checks: list[LimitCheck] = []
    for cls, limit in limits.class_max.items():
        actual = report.by_asset_class.get(cls, 0.0) / base
        checks.append(
            LimitCheck(
                kind=LimitKind.CLASS_MAX, label=cls.value, limit=limit, actual=actual,
                headroom_eur=(limit - actual) * base, overage_pp=(actual - limit) * 100.0,
                breached=actual > limit + _TOL,
            )
        )
    if limits.min_liquidity > 0.0:
        liquid = report.by_liquidity.get(LiquidityTier.LIQUID, 0.0) / base
        checks.append(
            LimitCheck(
                kind=LimitKind.MIN_LIQUIDITY, label="liquidité", limit=limits.min_liquidity, actual=liquid,
                headroom_eur=(liquid - limits.min_liquidity) * base,
                overage_pp=(limits.min_liquidity - liquid) * 100.0,
                breached=liquid < limits.min_liquidity - _TOL,
            )
        )
    checks.sort(key=lambda c: c.overage_pp, reverse=True)
    return RiskReport(base_eur=base, checks=checks)
```

- [ ] Run `.venv/Scripts/python -m pytest tests/test_risk.py -v` (PASS), `ruff check src tests` (clean).
- [ ] Commit:
```
git add src/patrimoine/risk.py tests/test_risk.py
git commit -F - <<'EOF'
feat: risk model + compute_risk (declared limits vs consolidated allocation)
EOF
```

---

### Task 2: `observe_risk` (read-only) in cfo.py

**Files:** Modify `src/patrimoine/cfo.py`; Test `tests/test_cfo.py` (append).

- [ ] **Append failing tests** to `tests/test_cfo.py`:
```python
import dataclasses
from patrimoine.risk import LimitCheck, LimitKind, RiskReport
from patrimoine.cfo import CfoObservation, observe_risk


def _risk(breached=True):
    return RiskReport(base_eur=241000.0, checks=[
        LimitCheck(LimitKind.CLASS_MAX, "real_estate", 0.50, 0.7469, -59500.0, 24.6888, breached),
        LimitCheck(LimitKind.CLASS_MAX, "crypto", 0.30, 0.1245, 42300.0, -17.55, False),
    ])


def test_observe_risk_reports_worst_breach():
    obs = observe_risk(_risk())
    assert obs.kind == "risk"
    assert "real_estate" in obs.message
    assert obs.metric == pytest.approx(24.6888, abs=1e-3)


def test_observe_risk_all_clear():
    obs = observe_risk(_risk(breached=False))
    assert obs.metric == 0.0 and "respect" in obs.message.lower()


def test_observe_risk_empty():
    obs = observe_risk(RiskReport(base_eur=0.0, checks=[]))
    assert obs.metric == 0.0 and "aucun actif" in obs.message.lower()


def test_observe_risk_is_advisory_only():
    obs = observe_risk(_risk())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))
```

- [ ] **Append to `src/patrimoine/cfo.py`** (merge import `from .risk import LimitKind, RiskReport` ruff-sorted):
```python
def observe_risk(report: RiskReport) -> CfoObservation:
    if not report.checks or report.base_eur == 0.0:
        return CfoObservation(kind="risk", message="Aucun actif à évaluer.", metric=0.0)
    breaches = report.breaches
    if not breaches:
        return CfoObservation(kind="risk", message="Toutes les limites respectées.", metric=0.0)
    worst = breaches[0]  # checks sorted by overage_pp desc -> breaches[0] is the worst breach
    if worst.kind == LimitKind.CLASS_MAX:
        verb = f"à ramener sous le plafond {worst.limit:.0%}"
    else:
        verb = f"à remonter au-dessus du plancher {worst.limit:.0%}"
    return CfoObservation(
        kind="risk",
        message=(
            f"Limite dépassée : {worst.label} à {worst.actual:.0%} — {verb} "
            f"({worst.headroom_eur:+,.0f} € d'écart à base constante, pas un retrait ; "
            f"observation, aucune action)."
        ),
        metric=worst.overage_pp,
    )
```
(No import cycle: risk imports consolidate/model; cfo importing risk is one-directional.)

- [ ] Run `pytest tests/test_cfo.py -v` (PASS), ruff clean. Commit:
```
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -F - <<'EOF'
feat: read-only observe_risk (worst breach, constant-base headroom, no action)
EOF
```

---

### Task 3: `load_limits` + `risk` CLI + e2e

**Files:** Modify `src/patrimoine/loader.py`, `src/patrimoine/cli.py`; Create `tests/fixtures/limits.yaml`; Test `tests/test_loader_risk.py` (new) + `tests/test_cli.py` (append).

- [ ] **Create `tests/fixtures/limits.yaml`:**
```yaml
class_max:
  crypto: 0.30
  real_estate: 0.50
min_liquidity: 0.15
```

- [ ] **Write failing tests.** `tests/test_loader_risk.py`:
```python
from pathlib import Path
from patrimoine.model import AssetClass
from patrimoine.loader import load_limits


def test_load_limits():
    limits = load_limits(Path(__file__).parent / "fixtures" / "limits.yaml")
    assert limits.class_max[AssetClass.REAL_ESTATE] == 0.50
    assert limits.min_liquidity == 0.15
```
Append to `tests/test_cli.py`:
```python
def test_risk_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "limits.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["risk", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0
    d = json.loads((data / "risk.json").read_text(encoding="utf-8"))
    assert d["base_eur"] == 241000.0
    breaches = [c for c in d["checks"] if c["breached"]]
    assert breaches and breaches[0]["label"] == "real_estate"
    assert breaches[0]["headroom_eur"] == pytest.approx(-59500.0)
    assert d["observation"]["kind"] == "risk"
    assert d["observation"]["advisory"] is True
```

- [ ] **Append `load_limits` to `src/patrimoine/loader.py`** (merge import `from .risk import LimitSet`):
```python
def load_limits(path: str | Path) -> LimitSet:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return LimitSet.model_validate(raw)
```

- [ ] **Add the `risk` subcommand in `src/patrimoine/cli.py`** (merge imports: `from .risk import compute_risk`, extend `from .cfo import ...` with `observe_risk`, extend `from .loader import ...` with `load_limits`). Add helpers near the others:
```python
def _risk_dict(report, observation) -> dict:
    return {
        "base_eur": report.base_eur,
        "checks": [
            {"kind": c.kind.value, "label": c.label, "limit": c.limit, "actual": c.actual,
             "headroom_eur": c.headroom_eur, "overage_pp": c.overage_pp, "breached": c.breached}
            for c in report.checks
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_risk(d: dict) -> None:
    breaches = [c for c in d["checks"] if c["breached"]]
    print(f"Garde-fous de risque (base actifs bruts {d['base_eur']:,.0f} EUR) : "
          f"{len(breaches)} dépassement(s)")
    for c in d["checks"]:
        mark = "⚠" if c["breached"] else " "
        print(f"  {mark} {c['label']:<12} réel {c['actual']:6.1%}  limite {c['limit']:6.1%}  "
              f"écart {c['headroom_eur']:+,.0f} €")
    print("  observation :", d["observation"]["message"])
```
Register the subparser (next to consolidate/allocate/tax) and add the branch in `main`:
```python
    k = sub.add_parser("risk", help="Garde-fous de risque vs des limites déclarées")
    k.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    k.add_argument("--root", default="robin", help="Entité racine")
    k.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
```
```python
    if args.command == "risk":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")
        limits = load_limits(data / "limits.yaml")
        source = prices  # --offline: manual prices only
        report = consolidate(group, args.root, source, fx)
        risk_report = compute_risk(report, limits)
        observation = observe_risk(risk_report)
        d = _risk_dict(risk_report, observation)
        (data / "risk.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_risk(d)
        return 0
```

- [ ] Run the FULL suite `.venv/Scripts/python -m pytest -v` (all pass, incl. the unchanged consolidate/allocate/tax e2e) + ruff clean. Commit:
```
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_loader_risk.py tests/test_cli.py tests/fixtures/limits.yaml
git commit -F - <<'EOF'
feat: load_limits + risk CLI subcommand + offline end-to-end
EOF
```

---

## Notes
- Trust: real_estate breach overage +24.6888pp, headroom −59500; crypto/liquidity OK. base 241000.
- `consolidate.py`/`model.py`/`valuation.py`/`allocation.py`/`tax.py` must not change.
- The observation reads ONLY `report.breaches`; headroom is a constant-base distance, not a withdrawal.

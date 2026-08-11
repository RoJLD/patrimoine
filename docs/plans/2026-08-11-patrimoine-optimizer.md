# Patrimoine — Optimiseur budget-de-risque déclaratif (sous-marche ②-opt) Implementation Plan

> TDD, commit after each task. `- [ ]` steps.

**Goal:** From declared per-class vols, propose an allocation by a closed-form inverse-vol rule (diagonal risk-budget) with a per-class sensitivity band, read-only and indicative.

## Global Constraints
- Identity `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution; no backticks in commit msgs (use `-F -` heredoc).
- Work in `c:/Users/rdenis/VScode/patrimoine` (master). pytest/ruff via `.venv/Scripts/python -m ...`.
- Do NOT modify model/valuation/consolidate/allocation/tax/risk. ADD optimizer.py; APPEND cfo.py/loader.py/cli.py (+ tests).
- `from __future__ import annotations`, UNQUOTED annotations, ruff clean.
- Read-only (no action field), no network (optimize does NOT load group/prices — purely declarative), real risk_model in git-ignored data/, only synthetic fixtures committed.
- **Pinned numbers:** vols `{crypto:0.40, equity:0.20, real_estate:0.20, cash:0.10}` → inv `{2.5,5,5,10}` total 22.5 → weights `{crypto 0.1111, equity 0.2222, real_estate 0.2222, cash 0.4444}`; risk_contribution_share 0.25 each; crypto band±0.25 = weight_high 0.1429 (σ→0.30), weight_low 0.0909 (σ→0.50); sorted desc → cash first.

---

### Task 1: `optimizer.py` model + optimize_risk_budget
**Files:** Create `src/patrimoine/optimizer.py`; Test `tests/test_optimizer.py`.

- [ ] **Failing tests** `tests/test_optimizer.py`:
```python
import pytest
from patrimoine.model import AssetClass
from patrimoine.optimizer import RiskModel, optimize_risk_budget

VOLS = {AssetClass.CRYPTO: 0.40, AssetClass.EQUITY: 0.20, AssetClass.REAL_ESTATE: 0.20, AssetClass.CASH: 0.10}


def test_riskmodel_rejects_bad_vol():
    with pytest.raises(ValueError):
        RiskModel(vols={AssetClass.CRYPTO: 0.0})
    with pytest.raises(ValueError):
        RiskModel(vols={})


def test_inverse_vol_weights_and_equal_risk_contribution():
    p = optimize_risk_budget(RiskModel(vols=VOLS), band_pct=0.25)
    by = {cp.asset_class: cp for cp in p.proposals}
    assert by[AssetClass.CASH].weight == pytest.approx(4 / 9)
    assert by[AssetClass.CRYPTO].weight == pytest.approx(1 / 9)
    assert by[AssetClass.CRYPTO].risk_contribution_share == pytest.approx(0.25)
    assert sum(cp.weight for cp in p.proposals) == pytest.approx(1.0)
    assert p.proposals[0].asset_class == AssetClass.CASH        # sorted by weight desc
    assert p.method == "diagonal_risk_budget"
    assert p.target.weights[AssetClass.CASH] == pytest.approx(4 / 9)
    assert p.assumptions                                        # non-empty caveats


def test_sensitivity_band():
    p = optimize_risk_budget(RiskModel(vols=VOLS), band_pct=0.25)
    by = {cp.asset_class: cp for cp in p.proposals}
    assert by[AssetClass.CRYPTO].weight_high == pytest.approx(0.142857, abs=1e-4)   # sigma 0.30
    assert by[AssetClass.CRYPTO].weight_low == pytest.approx(0.090909, abs=1e-4)    # sigma 0.50


def test_band_out_of_range_fails_loud():
    with pytest.raises(ValueError):
        optimize_risk_budget(RiskModel(vols=VOLS), band_pct=1.0)
    with pytest.raises(ValueError):
        optimize_risk_budget(RiskModel(vols=VOLS), band_pct=1.5)
```

- [ ] **Write `src/patrimoine/optimizer.py`:**
```python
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
        "Corrélations supposées NULLES : les classes corrélées positivement (crypto/equity) ont "
        "leur risque conjoint sous-estimé ; la concentration de risque réelle dépasse le budget déclaré.",
        "Volatilités FOURNIES par l'utilisateur (risk_model.yaml) — aucun estimé historique ; garbage-in.",
        "Les classes absentes de risk_model.yaml ne figurent PAS dans la proposition ; l'adopter comme "
        "cible complète impliquerait un poids 0 pour elles.",
        "Règle de budget de risque en forme close (inverse-vol normalisé) — aucune optimisation, pas un optimum.",
    ]
    return OptimizerProposal(
        method="diagonal_risk_budget", band_pct=band_pct, proposals=proposals,
        target=TargetAllocation(weights=w), assumptions=assumptions,
    )
```

- [ ] Run `pytest tests/test_optimizer.py -v` (PASS), ruff clean. Commit:
```
git add src/patrimoine/optimizer.py tests/test_optimizer.py
git commit -F - <<'EOF'
feat: optimizer model + optimize_risk_budget (declarative inverse-vol diagonal risk-budget)
EOF
```

---

### Task 2: `observe_optimizer` in cfo.py
**Files:** Modify `src/patrimoine/cfo.py`; Test `tests/test_cfo.py` (append).

- [ ] **Failing tests** (append to `tests/test_cfo.py`):
```python
import dataclasses
from patrimoine.model import AssetClass
from patrimoine.allocation import TargetAllocation
from patrimoine.optimizer import ClassProposal, OptimizerProposal
from patrimoine.cfo import CfoObservation, observe_optimizer


def _proposal():
    return OptimizerProposal(
        method="diagonal_risk_budget", band_pct=0.25,
        proposals=[ClassProposal(AssetClass.CASH, 0.4444, 0.40, 0.49, 0.25),
                   ClassProposal(AssetClass.CRYPTO, 0.1111, 0.0909, 0.1429, 0.25)],
        target=TargetAllocation(weights={AssetClass.CASH: 0.5556, AssetClass.CRYPTO: 0.4444}),
        assumptions=["Corrélations supposées nulles ..."],
    )


def test_observe_optimizer_reports_top_weight_and_caveat():
    obs = observe_optimizer(_proposal())
    assert obs.kind == "optimizer"
    assert "cash" in obs.message
    assert "corrélation" in obs.message.lower() or "corrélations" in obs.message.lower()
    assert "optimum" in obs.message.lower()          # explicitly says NOT an optimum
    assert obs.metric == pytest.approx(0.4444)


def test_observe_optimizer_is_advisory_only():
    obs = observe_optimizer(_proposal())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))
```

- [ ] **Append to `src/patrimoine/cfo.py`** (merge import `from .optimizer import OptimizerProposal` ruff-sorted):
```python
def observe_optimizer(proposal: OptimizerProposal) -> CfoObservation:
    top = proposal.proposals[0]  # sorted by weight desc
    return CfoObservation(
        kind="optimizer",
        message=(
            f"Budget de risque (forme close, bande ±{proposal.band_pct:.0%}) : "
            f"{top.asset_class.value} pondéré {top.weight:.0%} [{top.weight_low:.0%}–{top.weight_high:.0%}]. "
            f"⚠ corrélations nulles supposées → risque conjoint sous-estimé "
            f"(observation, aucune action, pas un optimum)."
        ),
        metric=top.weight,
    )
```

- [ ] Run `pytest tests/test_cfo.py -v` (PASS), ruff clean. Commit:
```
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -F - <<'EOF'
feat: read-only observe_optimizer (top weight + band + zero-correlation caveat, not an optimum)
EOF
```

---

### Task 3: `load_risk_model` + `optimize` CLI + e2e
**Files:** Modify `src/patrimoine/loader.py`, `src/patrimoine/cli.py`; Create `tests/fixtures/risk_model.yaml`; Test `tests/test_loader_opt.py` (new) + `tests/test_cli.py` (append).

- [ ] **Create `tests/fixtures/risk_model.yaml`:**
```yaml
vols:
  crypto: 0.40
  equity: 0.20
  real_estate: 0.20
  cash: 0.10
```

- [ ] **Failing tests.** `tests/test_loader_opt.py`:
```python
from pathlib import Path
from patrimoine.model import AssetClass
from patrimoine.loader import load_risk_model


def test_load_risk_model():
    m = load_risk_model(Path(__file__).parent / "fixtures" / "risk_model.yaml")
    assert m.vols[AssetClass.CRYPTO] == 0.40
```
Append to `tests/test_cli.py`:
```python
def test_optimize_end_to_end(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    (data / "risk_model.yaml").write_text((fixtures / "risk_model.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["optimize", "--data", str(data), "--band", "0.25"])
    assert rc == 0
    d = json.loads((data / "proposal.json").read_text(encoding="utf-8"))
    assert d["method"] == "diagonal_risk_budget"
    assert sum(v for v in d["target"].values()) == pytest.approx(1.0)
    assert d["proposals"][0]["asset_class"] == "cash"
    assert d["observation"]["kind"] == "optimizer"
    assert d["observation"]["advisory"] is True
    assert d["assumptions"]


def test_optimize_rejects_bad_band(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    (data / "risk_model.yaml").write_text((fixtures / "risk_model.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["optimize", "--data", str(data), "--band", "1.5"])
```

- [ ] **Append `load_risk_model` to `src/patrimoine/loader.py`** (merge import `from .optimizer import RiskModel`):
```python
def load_risk_model(path: str | Path) -> RiskModel:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return RiskModel.model_validate(raw)
```

- [ ] **Add the `optimize` subcommand in `src/patrimoine/cli.py`** (merge imports: `from .optimizer import optimize_risk_budget`, extend cfo import with `observe_optimizer`, extend loader import with `load_risk_model`). Helpers:
```python
def _optimizer_dict(proposal, observation) -> dict:
    return {
        "method": proposal.method,
        "band_pct": proposal.band_pct,
        "proposals": [
            {"asset_class": p.asset_class.value, "weight": p.weight, "weight_low": p.weight_low,
             "weight_high": p.weight_high, "risk_contribution_share": p.risk_contribution_share}
            for p in proposal.proposals
        ],
        "target": {k.value: v for k, v in proposal.target.weights.items()},
        "assumptions": proposal.assumptions,
        "observation": dataclasses.asdict(observation),
    }


def _print_optimizer(d: dict) -> None:
    print(f"Proposition de budget de risque ({d['method']}, bande ±{d['band_pct']:.0%}) :")
    for p in d["proposals"]:
        print(f"  {p['asset_class']:<12} {p['weight']:6.1%}  [{p['weight_low']:.1%}–{p['weight_high']:.1%}]")
    for a in d["assumptions"]:
        print("  ⚠", a)
    print("  observation :", d["observation"]["message"])
```
Subparser + branch (optimize does NOT load group/prices — declarative only):
```python
    p = sub.add_parser("optimize", help="Proposition de budget de risque (forme close, déclaratif)")
    p.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    p.add_argument("--band", type=float, default=0.25, help="Largeur de bande de sensibilité [0,1)")
```
```python
    if args.command == "optimize":
        if not 0.0 <= args.band < 1.0:
            parser.error("--band doit être dans [0, 1)")
        data = Path(args.data)
        model = load_risk_model(data / "risk_model.yaml")
        proposal = optimize_risk_budget(model, args.band)
        observation = observe_optimizer(proposal)
        d = _optimizer_dict(proposal, observation)
        (data / "proposal.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_optimizer(d)
        return 0
```

- [ ] Run FULL suite `pytest -v` (all pass incl. the other e2e) + ruff clean. Commit:
```
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_loader_opt.py tests/test_cli.py tests/fixtures/risk_model.yaml
git commit -F - <<'EOF'
feat: load_risk_model + optimize CLI subcommand + end-to-end
EOF
```

---
## Notes
- Trust: cash weight 4/9≈0.4444 (top), crypto 1/9 with band [0.0909, 0.1429], RC share 0.25 each. method never 'optimum'.
- `optimize` is declarative: it does NOT consolidate or load prices → no network. band∈[0,1) fail-loud at both optimize_risk_budget and the CLI.
- model/valuation/consolidate/allocation/tax/risk must not change.

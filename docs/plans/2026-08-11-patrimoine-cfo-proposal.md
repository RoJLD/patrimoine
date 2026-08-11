# Patrimoine — Proposition CFO (marche ④) Implementation Plan

> TDD, commit after each task. `- [ ]` steps.

**Goal:** Compose the allocation drift (②) and latent tax (③) into read-only rebalancing legs ranked by drift need, tax as indicative annotation.

## Global Constraints
- Identity `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution; no backticks in commit msgs (use `-F -` heredoc).
- Work in `c:/Users/rdenis/VScode/patrimoine` (master). pytest/ruff via `.venv/Scripts/python -m ...`.
- Do NOT modify model/valuation/consolidate/allocation/tax/risk/optimizer. ADD proposal.py; APPEND cfo.py/cli.py (+ tests). Reuses load_target + load_tax_rules (no loader edit).
- `from __future__ import annotations`, UNQUOTED annotations, ruff clean.
- Read-only (no action field), no network, real data in git-ignored data/ (only synthetic fixtures committed).
- **Pinned numbers:** on the synthetic group (cost_basis-enriched) + target.yaml: drift real_estate +54.6888pp (over, delta −131800), equity −35.44 (+85400), crypto −17.55 (+42300), cash −1.70 (+4100); latent tax by class: real_estate 7500, equity 900, crypto 3000, cash 0. Headline leg = real_estate, direction "alléger", latent_tax_eur 7500, liquid False.

---

### Task 1: `proposal.py` model + compute_proposal
**Files:** Create `src/patrimoine/proposal.py`; Test `tests/test_proposal.py`.

- [ ] **Failing tests** `tests/test_proposal.py`:
```python
import pytest
from patrimoine.model import AssetClass
from patrimoine.allocation import ClassDrift, DriftReport
from patrimoine.tax import TaxReport
from patrimoine.proposal import compute_proposal


def _drift():
    return DriftReport(base_eur=241000.0, drifts=[
        ClassDrift(AssetClass.REAL_ESTATE, 0.7469, 0.20, 54.6888, -131800.0),
        ClassDrift(AssetClass.EQUITY, 0.0456, 0.40, -35.44, 85400.0),
        ClassDrift(AssetClass.CRYPTO, 0.1245, 0.30, -17.55, 42300.0),
        ClassDrift(AssetClass.CASH, 0.0830, 0.10, -1.70, 4100.0),
    ])


def _tax():
    return TaxReport(gross_value_eur=241000.0, latent_gain_eur=43500.0, latent_tax_eur=11400.0,
                     after_tax_net_worth_eur=139600.0,
                     by_entity={}, by_asset_class={AssetClass.REAL_ESTATE: 7500.0, AssetClass.EQUITY: 900.0,
                                                   AssetClass.CRYPTO: 3000.0, AssetClass.CASH: 0.0},
                     unknown_cost_basis=[])


def test_proposal_ranked_by_drift_not_tax():
    p = compute_proposal(_drift(), _tax())
    assert p.legs[0].asset_class == AssetClass.REAL_ESTATE       # biggest drift, NOT lowest tax
    assert p.legs[0].direction == "alléger"                      # over-weighted
    assert p.legs[0].delta_eur == pytest.approx(-131800.0)
    assert p.legs[0].latent_tax_eur == pytest.approx(7500.0)     # tax = annotation
    assert p.legs[0].liquid is False                             # real_estate illiquid
    assert [leg.asset_class for leg in p.legs] == [c.asset_class for c in _drift().drifts]


def test_target_class_absent_from_tax_no_keyerror():
    drift = DriftReport(base_eur=100.0, drifts=[ClassDrift(AssetClass.OTHER, 0.0, 0.5, -50.0, 50.0)])
    tax = TaxReport(gross_value_eur=100.0, latent_gain_eur=0.0, latent_tax_eur=0.0,
                    after_tax_net_worth_eur=100.0, by_entity={}, by_asset_class={}, unknown_cost_basis=[])
    p = compute_proposal(drift, tax)                             # .get guard -> no KeyError
    assert p.legs[0].latent_tax_eur == 0.0
    assert p.legs[0].direction == "renforcer"
```

- [ ] **Write `src/patrimoine/proposal.py`:**
```python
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
                direction="alléger" if cd.delta_eur < 0 else "renforcer",
                delta_eur=cd.delta_eur,
                drift_pp=cd.drift_pp,
                latent_tax_eur=tax.by_asset_class.get(cls, 0.0),  # indicative annotation, not a ranking key
                liquid=LIQUIDITY.get(cls, LiquidityTier.ILLIQUID) == LiquidityTier.LIQUID,
            )
        )
    return CfoProposal(base_eur=drift.base_eur, legs=legs)
```

- [ ] Run `pytest tests/test_proposal.py -v` (PASS), ruff clean. Commit:
```
git add src/patrimoine/proposal.py tests/test_proposal.py
git commit -F - <<'EOF'
feat: CFO proposal model + compute_proposal (drift-ranked legs, tax as annotation)
EOF
```

---

### Task 2: `observe_proposal` in cfo.py
**Files:** Modify `src/patrimoine/cfo.py`; Test `tests/test_cfo.py` (append).

- [ ] **Failing tests** (append to `tests/test_cfo.py`):
```python
import dataclasses
from patrimoine.model import AssetClass
from patrimoine.proposal import CfoProposal, ProposalLeg
from patrimoine.cfo import CfoObservation, observe_proposal


def _cfo_proposal():
    return CfoProposal(base_eur=241000.0, legs=[
        ProposalLeg(AssetClass.REAL_ESTATE, "alléger", -131800.0, 54.6888, 7500.0, False),
        ProposalLeg(AssetClass.EQUITY, "renforcer", 85400.0, -35.44, 900.0, True),
    ])


def test_observe_proposal_headlines_biggest_drift_with_tax_and_illiquid():
    obs = observe_proposal(_cfo_proposal())
    assert obs.kind == "proposal"
    assert "real_estate" in obs.message
    assert "7" in obs.message                    # latent tax annotation ~7500
    assert "illiquide" in obs.message.lower()    # inline illiquidity caveat
    assert obs.metric == pytest.approx(54.6888, abs=1e-3)


def test_observe_proposal_empty():
    obs = observe_proposal(CfoProposal(base_eur=0.0, legs=[]))
    assert obs.metric == 0.0


def test_observe_proposal_is_advisory_only():
    obs = observe_proposal(_cfo_proposal())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))
```

- [ ] **Append to `src/patrimoine/cfo.py`** (merge import `from .proposal import CfoProposal` ruff-sorted):
```python
def observe_proposal(proposal: CfoProposal) -> CfoObservation:
    if not proposal.legs:
        return CfoObservation(kind="proposal", message="Aucune dérive à rééquilibrer.", metric=0.0)
    top = proposal.legs[0]  # biggest drift (ranked by |drift_pp| desc)
    tax_note = ""
    if top.direction == "alléger" and top.latent_tax_eur > 0.0:
        tax_note = f" — alléger réaliserait ~{top.latent_tax_eur:,.0f} € d'impôt latent (annotation indicative)"
    liq_note = "" if top.liquid else " ; classe ILLIQUIDE (rééquilibrage difficile)"
    return CfoObservation(
        kind="proposal",
        message=(
            f"Plus grosse dérive : {top.asset_class.value} à {top.direction} de "
            f"{abs(top.delta_eur):,.0f} € (dérive {top.drift_pp:+.1f}pp){tax_note}{liq_note} "
            f"(indicatif, aucune action ; l'humain décide)."
        ),
        metric=abs(top.drift_pp),
    )
```
(No import cycle: proposal imports allocation/consolidate/tax/model; cfo importing proposal is one-directional.)

- [ ] Run `pytest tests/test_cfo.py -v` (PASS), ruff clean. Commit:
```
git add src/patrimoine/cfo.py tests/test_cfo.py
git commit -F - <<'EOF'
feat: read-only observe_proposal (biggest-drift headline, tax annotation, illiquidity caveat)
EOF
```

---

### Task 3: `propose` CLI + e2e
**Files:** Modify `src/patrimoine/cli.py`; Test `tests/test_cli.py` (append).

- [ ] **Failing test** (append to `tests/test_cli.py`):
```python
def test_propose_end_to_end_offline(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    data = tmp_path / "data"
    data.mkdir()
    for name in ("group.yaml", "prices.yaml", "fx.yaml", "target.yaml"):
        (data / name).write_text((fixtures / name).read_text(encoding="utf-8"), encoding="utf-8")
    rc = main(["propose", "--data", str(data), "--offline", "--root", "robin"])
    assert rc == 0
    d = json.loads((data / "cfo_proposal.json").read_text(encoding="utf-8"))
    assert d["legs"][0]["asset_class"] == "real_estate"
    assert d["legs"][0]["direction"] == "alléger"
    assert d["legs"][0]["latent_tax_eur"] == pytest.approx(7500.0)
    assert d["observation"]["kind"] == "proposal"
    assert d["observation"]["advisory"] is True
```

- [ ] **Add the `propose` subcommand in `src/patrimoine/cli.py`** (merge imports: `from .allocation import compute_drift` (may already exist), `from .tax import compute_latent_tax` (may already exist), `from .proposal import compute_proposal`, extend cfo import with `observe_proposal`; load_target + load_tax_rules already imported). Helpers:
```python
def _proposal_dict(proposal, observation) -> dict:
    return {
        "base_eur": proposal.base_eur,
        "legs": [
            {"asset_class": leg.asset_class.value, "direction": leg.direction, "delta_eur": leg.delta_eur,
             "drift_pp": leg.drift_pp, "latent_tax_eur": leg.latent_tax_eur, "liquid": leg.liquid}
            for leg in proposal.legs
        ],
        "observation": dataclasses.asdict(observation),
    }


def _print_proposal(d: dict) -> None:
    print(f"Proposition de rééquilibrage (indicatif, base {d['base_eur']:,.0f} EUR) :")
    for leg in d["legs"]:
        liq = "" if leg["liquid"] else "  [illiquide]"
        print(f"  {leg['asset_class']:<12} {leg['direction']:<10} {leg['delta_eur']:+,.0f} €  "
              f"(dérive {leg['drift_pp']:+.1f}pp; impôt latent {leg['latent_tax_eur']:,.0f} €){liq}")
    print("  observation :", d["observation"]["message"])
```
Subparser + branch:
```python
    pr = sub.add_parser("propose", help="Proposition de rééquilibrage (dérive + impôt, indicatif)")
    pr.add_argument("--data", required=True, help="Répertoire des données (git-ignoré)")
    pr.add_argument("--root", default="robin", help="Entité racine")
    pr.add_argument("--offline", action="store_true", help="N'utilise que les prix manuels (aucun réseau)")
```
```python
    if args.command == "propose":
        data = Path(args.data)
        group = load_group(data / "group.yaml")
        prices = load_prices(data / "prices.yaml")
        fx = load_fx(data / "fx.yaml")
        target = load_target(data / "target.yaml")
        rules = load_tax_rules(data / "tax_rules.yaml")
        source = prices  # --offline
        report = consolidate(group, args.root, source, fx)
        drift = compute_drift(report, target)
        tax = compute_latent_tax(group, args.root, source, fx, rules, report.net_worth_eur)
        proposal = compute_proposal(drift, tax)
        observation = observe_proposal(proposal)
        d = _proposal_dict(proposal, observation)
        (data / "cfo_proposal.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        _print_proposal(d)
        return 0
```

- [ ] Run FULL suite `pytest -v` (all pass) + ruff clean. Commit:
```
git add src/patrimoine/cli.py tests/test_cli.py
git commit -F - <<'EOF'
feat: propose CLI subcommand (tax-aware rebalancing proposal) + end-to-end
EOF
```

---
## Notes
- Trust: headline = real_estate to alléger −131800 €, drift +54.69pp, latent tax annotation 7500 €, illiquid. Ranked by DRIFT, never by tax.
- Writes cfo_proposal.json (NOT proposal.json — that's the optimizer's).
- model/valuation/consolidate/allocation/tax/risk/optimizer must not change; reuses load_target + load_tax_rules.

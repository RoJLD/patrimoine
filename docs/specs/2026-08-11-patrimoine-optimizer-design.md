# Patrimoine — sous-marche ②-optimiseur : budget de risque déclaratif (forme close)

Status: current
Date: 2026-08-11
Related: `2026-08-10-patrimoine-allocation-target-drift-design.md` (produit une `TargetAllocation`,
que ② `allocate` peut consommer). Conçu par le workflow de design multi-agent + revue adversariale
opus (verdict sound) ; fork tranché par le propriétaire = **déclaratif** ; findings intégrés.

## 1. Contexte / problème
② `allocate` compare à une cible déclarée par l'humain. Ce barreau **propose** une cible, à partir
d'une vue de risque déclarée — sans jamais aller chercher de données historiques (garbage-in +
réseau + non-déterminisme = un autre barreau, explicite, plus tard).

## 2. Goal
Depuis des **volatilités par classe déclarées** (`risk_model.yaml`), produire une cible
d'allocation par une **règle forme-close** (inverse-vol normalisé = budget de risque égal sous
corrélation nulle), avec une **bande de sensibilité** par classe, et des **hypothèses
conséquence-spécifiques**. Lecture-seule, indicatif : c'est une **proposition** que l'humain
décide d'adopter (comme cible de ② `allocate`) ou non. **Ce n'est PAS un « optimum »** (aucune
optimisation/recherche), et les vols sont des **estimés déclarés, pas la vérité**.

## 3. Design

### 3.1 Le modèle (nouveau `src/patrimoine/optimizer.py`)
- **`RiskModel`** (pydantic) : `vols: dict[AssetClass, float]`, validé fail-loud (non vide ; chaque
  vol > 0).
- **`ClassProposal`** (frozen) : `asset_class · weight · weight_low · weight_high ·
  risk_contribution_share` (part normalisée du budget de risque, somme à 1).
- **`OptimizerProposal`** : `method` (= `"diagonal_risk_budget"`, **jamais "optimum"**) · `band_pct`
  · `proposals: list[ClassProposal]` (triés par `weight` déc.) · `target: TargetAllocation` (les
  poids proposés, réutilisables par `allocate`) · `assumptions: list[str]`.

### 3.2 Le calcul (`optimize_risk_budget(model, band_pct=0.25) -> OptimizerProposal`)
- **Validation fail-loud (finding intégré)** : `0.0 <= band_pct < 1.0` (≥ 1.0 → sigma·(1−band) ≤ 0 →
  ZeroDivisionError / vol négative). Rejeté aussi au niveau CLI (`--band`).
- **Poids** : `w_i = (1/σ_i) / Σ(1/σ_j)` (inverse-vol normalisé). Sous corrélation nulle c'est le
  budget de risque égal : `RC_i = w_i·σ_i` est constant → `risk_contribution_share` uniforme (1/N).
- **Bande par classe** : `weight_high_i` = recomputé avec σ_i·(1−band) (autres inchangés) ;
  `weight_low_i` = avec σ_i·(1+band). (Perturbation d'UNE classe à la fois — une perturbation
  uniforme laisserait les poids relatifs inchangés.)
- `target = TargetAllocation(weights=w)` (somme à 1 → passe le validateur de ②).
- **`assumptions` conséquence-spécifiques (findings intégrés)** : (a) corrélations nulles → risque
  conjoint crypto/equity **sous-estimé**, concentration réelle > budget déclaré ; (b) vols
  **déclarées** par l'utilisateur, pas d'estimé historique (garbage-in) ; (c) classes **absentes**
  de `risk_model.yaml` → poids 0 (piège si la proposition est adoptée telle quelle comme cible) ;
  (d) **forme close, pas un optimum**.

### 3.3 L'observation CFO (étend `cfo.py`, lecture seule)
- `observe_optimizer(proposal) -> CfoObservation` : `kind="optimizer"` ; message = classe la plus
  pondérée + sa bande + le caveat corrélations-nulles + « observation, aucune action, pas un
  optimum » ; `metric = top.weight`. `advisory=True`, aucun champ d'action.

### 3.4 CLI + loader
- `load_risk_model(path) -> RiskModel`.
- `patrimoine optimize --data <dir> [--band 0.25]` : charge `risk_model.yaml` → `optimize_risk_budget`
  → écrit `proposal.json` + rapport texte + `observe_optimizer`. **Ne charge PAS le groupe/prix**
  (purement déclaratif — pas de consolidate, pas de réseau). `--band` hors [0,1) → `parser.error`.

### 3.5 Tests, fixture & CI
- Fixture `tests/fixtures/risk_model.yaml` : `vols {crypto:0.40, equity:0.20, real_estate:0.20,
  cash:0.10}` → poids `{crypto 1/9≈0.111, equity 2/9≈0.222, real_estate 2/9, cash 4/9≈0.444}`,
  `risk_contribution_share` = 0.25 chacun ; crypto band ±0.25 = [0.0909, 0.1429]. cash le plus pondéré.
- **TDD** : `RiskModel` validation (vol ≤ 0 / vide → raise) ; `optimize_risk_budget` (poids/RC/bande
  connus ; **band_pct=1.0 et 1.5 → raise**) ; `observe_optimizer` advisory-only + caveat ; e2e
  `optimize` offline. Zéro réseau.

## 4. Scope boundaries (hors-scope)
- **Pas de mean-variance, pas de corrélations, pas d'estimés historiques/données** (fork tranché =
  déclaratif ; les estimés = un barreau séparé explicite). Pas de conseil/action. `model.py`/
  `valuation.py`/`consolidate.py`/`allocation.py`/`tax.py`/`risk.py` **inchangés** (optimizer ajoute
  optimizer.py, étend cfo.py/loader.py/cli.py).

## 5. Open questions / gates
1. Méthode = **déclaratif inverse-vol** (tranché) ; nommé `diagonal_risk_budget`, jamais optimum.
2. `band_pct ∈ [0,1)` fail-loud (tranché).
3. `risk_model.yaml` doit couvrir toute classe réellement détenue, sinon la proposition est
   partielle (poids 0 implicite) — dit dans `assumptions`.

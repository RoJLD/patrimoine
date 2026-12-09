# Patrimoine — marche ② : allocation cible + dérive

Status: current
Date: 2026-08-10
Related:
- `2026-08-10-patrimoine-consolidation-walking-skeleton-design.md` (marche ① — le
  socle consolidé que ② étend : `ConsolidatedReport.by_asset_class` / `gross_assets_eur`,
  le port `CfoObservation` lecture-seule).
- `2026-08-10-platform-coverage-strategy-design.md` (<private research repo> — la carte au-dessus ;
  ② = 2ᵉ barreau de la *maturity ladder* du bloc Patrimoine).

---

## 1. Contexte / problème

La marche ① (consolidation) est bâtie et publiée (`github.com/RoJLD/patrimoine`,
master) : graphe d'entités typé, valorisation injectable EUR, consolidation
proportionnelle avec élimination inter-co, ventilations par entité/classe/liquidité,
et une observation CFO lecture-seule (concentration).

La *maturity ladder* du bloc est ① consolidation → **② allocation** → ③ fiscal → ④
proposition CFO. La marche ② ajoute une **couche d'allocation** sur la vue
consolidée. Décision de cadrage (brainstorm 2026-08-10) : commencer par la forme
**cible + dérive** ; l'**optimiseur** (mean-variance/risk-parity) et les **garde-fous
de risque** (limites/plafonds) sont des **sous-marches ultérieures** (hors-scope §4).

Aujourd'hui : rien ne dit si le patrimoine consolidé **s'écarte** d'une stratégie
d'allocation voulue.

## 2. Goal

Sur la vue consolidée, comparer l'allocation **réelle** (par classe d'actif) à une
allocation **cible déclarée**, et émettre la **dérive** (écart par classe, en points
de % et en €) + une **observation CFO consultative** de rééquilibrage. **Purement
descriptif — l'outil dit l'écart, il n'agit jamais** (invariants 5 & 11 : l'humain
exerce ; aucune surface d'ordre). Succès = voir, honnêtement, de combien on dérive et
quels mouvements € rétabliraient la cible, avec un code testé sans réseau et des
données perso (positions **et** cible) jamais commitées.

## 3. Design

### 3.1 Le modèle (nouveau `src/patrimoine/allocation.py`)

- **`TargetAllocation`** (pydantic) : `weights: dict[AssetClass, float]`. Validé
  fail-loud : chaque poids ∈ [0, 1] **et** `Σ ≈ 1.0` (tolérance ~1e-6). C'est la
  stratégie déclarée (ex. `{equity:0.40, crypto:0.30, real_estate:0.20, cash:0.10}`).
- **`ClassDrift`** : `asset_class` · `actual_weight` · `target_weight` · `drift_pp`
  (points de %) · `delta_eur` (+ = acheter / − = alléger).
- **`DriftReport`** : `base_eur` · `drifts: list[ClassDrift]` (trié par `|drift_pp|`
  décroissant).

### 3.2 Le calcul de dérive (`compute_drift(report, target) -> DriftReport`)

- **Base d'allocation = les actifs bruts** (`report.gross_assets_eur`, ventilés par
  `report.by_asset_class` — déjà pondérés à la quote-part par ①). C'est l'allocation
  d'actifs standard ; le passif (prêt immo) est du **financement**, traité à part.
- Pour chaque classe de l'**union** (cible ∪ réel) : `actual = by_asset_class.get(c,0)
  / base` ; `target = weights.get(c, 0)` ; `drift_pp = (actual − target)·100` ;
  `delta_eur = (target − actual)·base`. Les `delta_eur` **somment à 0** (rééquilibrage
  interne, sans apport externe).
- Cas base ≤ 0 (aucun actif) : `DriftReport(base_eur=0, drifts=[])` (pas de division
  par zéro).

### 3.3 L'observation CFO de dérive (étend `src/patrimoine/cfo.py`, lecture seule)

- Nouveau `observe_drift(drift: DriftReport) -> CfoObservation` : réutilise le type
  `CfoObservation` de ① (`kind="drift"`) ; `message` = la classe la plus dérivée (ex.
  « Dérive max : crypto surpondéré +8.0pp → −12 000 € à alléger (observation, aucune
  action) ») ; `metric` = max `|drift_pp|` (0.0 si aucune dérive). `advisory=True`,
  **aucun champ d'action** — contrat lecture-seule identique à ①. L'`observe()`
  concentration de ① reste inchangé.

### 3.4 Ingestion + CLI

- **Loader** : `load_target(path) -> TargetAllocation` (YAML `data/target.yaml` :
  `asset_class: weight`).
- **CLI** : nouveau sous-commande `patrimoine allocate --data <dir> [--offline]
  [--root robin]` : charge groupe + prix + fx (comme ①) + **cible** → `consolidate`
  (réutilisé) → `compute_drift` → écrit `drift.json` + imprime un rapport de dérive
  texte + l'`observe_drift`. Sous-commande séparée (concerns propres, composable),
  `consolidate` de ① inchangé.

### 3.5 Tests & CI

- **TDD**, unitaires : validation `TargetAllocation` (Σ≠1 fail-loud, poids hors
  [0,1]) ; `compute_drift` sur le groupe synthétique de ① (dérives connues + **Σ
  delta_eur = 0**) ; `observe_drift` (advisory-only — champs disjoints de tout verbe
  d'action ; message = plus grosse dérive) ; e2e `allocate` offline (nombres de
  `drift.json`). Fixture `tests/fixtures/target.yaml`. **Zéro réseau** (sources
  injectables, réutilise le harnais de ①). La CI existante (`ruff check` + `pytest`)
  couvre le nouveau code sans modification.

### 3.6 Alternatives considérées

- **②-optimiseur** (mean-variance / risk-parity / risk-budgeting) — rejeté *comme
  départ* : exige une couche d'estimation rendement/covariance (garbage-in) + une
  grosse dépendance ; prématuré. **Sous-marche ultérieure.**
- **②-garde-fous de risque** (limites/plafonds déclarés + trims) — rejeté comme
  départ : utile et léger, mais la cible+dérive est le besoin premier. **Sous-marche
  ultérieure, combinable.**

## 4. Scope boundaries (hors-scope)

- **②-optimiseur** et **②-garde-fous de risque** (sous-marches ultérieures).
- **Allocation par entité** (② = niveau **groupe consolidé** seulement).
- **Base nette de passif** (② = actifs bruts ; l'allocation liability-adjusted est un
  raffinement ultérieur).
- **Rééquilibrage fiscal-aware** (= marche ③) ; toute **action / ordre / provisioning**
  (**jamais** — invariant 5).
- **Granularité sous-classe** (on reste au niveau `AssetClass`).

## 5. Open questions / gates

1. **Base d'allocation** = actifs bruts (tranché ; raffinement « net de passif »
   noté §4).
2. **Emplacement de la cible** = `data/target.yaml` **git-ignoré** (tranché ; c'est
   une donnée de stratégie perso, même convention que les positions ; fixture
   synthétique committée pour les tests).
3. **Classes absentes de la cible** = poids cible 0 (donc surpondération = toute leur
   présence réelle) ; classes réelles absentes = union prise en compte (tranché §3.2).

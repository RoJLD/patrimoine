# Patrimoine — sous-marche ②-risk : garde-fous de risque déclarés

Status: current
Date: 2026-08-11
Related:
- `2026-08-10-patrimoine-allocation-target-drift-design.md` (marche ② — même pattern :
  déclarer → comparer au consolidé → observation lecture-seule).
- `2026-08-10-patrimoine-consolidation-walking-skeleton-design.md` (socle : `ConsolidatedReport`,
  `CfoObservation`, `LIQUIDITY`).

Conçu par le workflow de design multi-agent (2026-08-11), revue adversariale opus = **sound**
(read-only ✓, zéro-réseau ✓, YAGNI ✓, honnête ✓) ; les findings mécaniques ci-dessous sont
intégrés au design.

---

## 1. Contexte / problème

Après ① consolidation, ② allocation-cible, ③ impôt latent : rien ne vérifie que le patrimoine
consolidé **respecte des limites de risque déclarées** (plafond par classe, plancher de
liquidité). C'est le complément « garde-fous » de l'allocation.

## 2. Goal

Sur le consolidé, comparer l'allocation réelle à des **limites déclarées** (plafond de poids
par classe d'actif + plancher de liquidité) et **signaler les dépassements**, via une
observation CFO **lecture-seule, indicative**. **L'outil dit l'écart au plafond, il n'agit
jamais.** Succès = voir honnêtement quelles limites sont franchies et de combien, testé sans
réseau, données réelles jamais commitées.

## 3. Design

### 3.1 Le modèle (nouveau `src/patrimoine/risk.py`)

- **`LimitSet`** (pydantic) : `class_max: dict[AssetClass, float]` (plafond de poids par classe,
  chacun ∈ [0,1], validé fail-loud) + `min_liquidity: float` (plancher de fraction liquide ∈
  [0,1]).
- **`LimitKind`** (enum) : `CLASS_MAX`, `MIN_LIQUIDITY`.
- **`LimitCheck`** (frozen) : `kind` · `label` (nom de classe, ou "liquidité") · `limit` (poids
  cible) · `actual` (poids réel) · `headroom_eur` (écart signé à la frontière, **base
  constante** ; positif = marge sous le plafond / au-dessus du plancher, négatif = dépassement)
  · `overage_pp` (points de % de dépassement ; ≤ 0 si conforme) · `breached` (bool).
- **`RiskReport`** : `base_eur` · `checks: list[LimitCheck]` (triés par `overage_pp` décroissant)
  · propriété `breaches` = `[c for c in checks if c.breached]`.

### 3.2 Le calcul (`compute_risk(report: ConsolidatedReport, limits: LimitSet) -> RiskReport`)

- `base = report.gross_assets_eur`. Si `base <= 0` → `RiskReport(0.0, [])`.
- **Plafond par classe** (pour chaque `c` de `limits.class_max`) : `actual = by_asset_class.get(c,0)/base`,
  `limit = class_max[c]`, `overage_pp = (actual − limit)*100`, `headroom_eur = (limit −
  actual)*base` (positif = marge sous le plafond), `breached = actual > limit + 1e-9`.
- **Plancher de liquidité** : `liquid = by_liquidity.get(LIQUID,0)/base`, `overage_pp = (limit −
  liquid)*100` (dépassement = manque de liquidité), `headroom_eur = (liquid − limit)*base`
  (positif = marge au-dessus du plancher), `breached = liquid < limit − 1e-9`.
- **`breached` calculé UNE fois** (tolérance 1e-9) et stocké ; la propriété `breaches` ne
  recompute pas le seuil.
- **Honnêteté (finding intégré)** : `headroom_eur` est un **écart à la frontière à base
  constante = une cible de réallocation, PAS un montant à retirer** (un retrait réduit la base
  et sous-corrige). Le message et le spec le disent ; verbe « à ramener sous le plafond », pas
  « à retirer ».

### 3.3 L'observation CFO de risque (étend `src/patrimoine/cfo.py`, lecture seule)

- `observe_risk(report: RiskReport) -> CfoObservation` : `kind="risk"`.
  - `checks` vide **ou** `base_eur == 0` → « Aucun actif à évaluer. », `metric=0.0` (convention
    du socle — **finding intégré**, ne pas annoncer un faux « tout respecté »).
  - **sinon garder sur `report.breaches`** (PAS `checks[0]`, qui est une ligne de marge à
    `overage_pp` négatif quand tout est conforme — **finding intégré**) : s'il y a des
    dépassements → `worst = report.breaches[0]`, message « Limite dépassée : {label} à {actual:.0%}
    (plafond {limit:.0%}) → {headroom_eur:+,.0f} € à ramener sous le plafond (observation, aucune
    action). », `metric = worst.overage_pp`.
  - sinon → « Toutes les limites respectées. », `metric=0.0`.
- `advisory=True`, **aucun champ d'action** — contrat identique aux autres `observe_*`.

### 3.4 Ingestion + CLI

- **Loader** : `load_limits(path) -> LimitSet` (`data/limits.yaml` : `class_max: {crypto: 0.30,
  ...}` + `min_liquidity: 0.15`).
- **CLI** : nouveau sous-commande `patrimoine risk --data <dir> [--offline] [--root robin]` :
  charge groupe + prix + fx + **limites** → `consolidate` → `compute_risk` → écrit `risk.json` +
  rapport texte + `observe_risk`. `consolidate`/`allocate`/`tax` inchangés.

### 3.5 Tests, fixture & CI

- **Fixture** `tests/fixtures/limits.yaml` (sous `tests/`, committée). Sur le groupe synthétique
  (gross 241 000 ; poids réels crypto 12.4 % / equity 4.6 % / cash 8.3 % / real_estate 74.7 %) et
  des limites `{crypto:0.30, real_estate:0.50}` + `min_liquidity:0.15` : real_estate **dépasse**
  (74.7 % > 50 %, overage +24.7pp, headroom −59 500 €), crypto OK (marge), liquidité OK (25.4 % >
  15 %). Nombres à figer dans les tests.
- **TDD** : `LimitSet` validation (poids hors [0,1] fail-loud) ; `compute_risk` (dépassement
  connu + marge + tri par overage + base≤0 → vide) ; `observe_risk` (garde sur `breaches`,
  empty→« Aucun actif », advisory-only) ; e2e `risk` offline (nombres de `risk.json`). **Zéro
  réseau.**

## 4. Scope boundaries (hors-scope)

- Ne modélise pas la volatilité/VaR (ce sont des **limites d'allocation déclaratives**, pas une
  mesure de risque statistique — ça, c'est ②-optimiseur/futur). Pas de compensation, pas de
  conseil, pas d'action (**jamais** — invariant 5). `consolidate.py`/`model.py`/`valuation.py`/
  `allocation.py`/`tax.py` **inchangés**.

## 5. Open questions / gates

1. `headroom_eur` = écart à base constante (réallocation), **pas un retrait** (tranché §3.2, dit
   explicitement dans le message + doc).
2. Limites déclarées dans `data/limits.yaml` git-ignoré (donnée perso) ; fixture synthétique
   committée sous `tests/fixtures/`.
3. Les checks avec marge portent un `overage_pp` négatif et un `headroom_eur` de signe dépendant
   du `kind` → interprétés via `(kind, breached)` ; l'observation ne lit que `breaches` (tranché).

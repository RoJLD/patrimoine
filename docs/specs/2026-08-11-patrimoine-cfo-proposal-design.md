# Patrimoine — marche ④ : proposition CFO (rééquilibrage, indicatif)

Status: current
Date: 2026-08-11
Related: `2026-08-10-patrimoine-allocation-target-drift-design.md` (② dérive) +
`2026-08-10-patrimoine-latent-tax-design.md` (③ impôt latent). La coiffe de l'échelle. Conçu par
le workflow de design + revue adversariale opus (needs-revision, honest_ok true) ; fork tranché
par le propriétaire = **classer par besoin de dérive, l'impôt en annotation** ; findings intégrés.

## 1. Contexte / problème
② dit la dérive, ③ dit l'impôt latent. Rien ne les **compose** en une suggestion de
rééquilibrage lisible. ④ = un **combinateur pur** des sorties de ①②③ (jamais leurs internes,
invariant 6).

## 2. Goal
Composer la dérive (②) et l'impôt latent (③) en **jambes de rééquilibrage** (alléger/renforcer par
classe), **classées par ampleur de dérive** (le vrai besoin), avec l'impôt latent en **annotation
indicative** — **jamais** un classement « levier le moins cher » (le piège que la revue a attrapé :
`zero_tax` confond cash / perte / coût-inconnu). Lecture-seule, indicatif, l'humain décide.

## 3. Design

### 3.1 Le modèle (nouveau `src/patrimoine/proposal.py`)
- **`ProposalLeg`** (frozen) : `asset_class · direction` ("alléger"|"renforcer") · `delta_eur`
  (+renforcer/−alléger, de la dérive) · `drift_pp` · `latent_tax_eur` (impôt latent pondéré de la
  classe = **annotation indicative, PAS un taux**) · `liquid` (bool).
- **`CfoProposal`** : `base_eur` · `legs: list[ProposalLeg]` (classées par `|drift_pp|` déc. — ordre
  de la dérive de ②).

### 3.2 Le calcul (`compute_proposal(drift: DriftReport, tax: TaxReport) -> CfoProposal`)
- **Prend uniquement les rapports ②③** (jamais le groupe/les internes). **N'indexe PAS
  `report.by_asset_class[cls]`** (le KeyError que la revue a attrapé) — la dérive porte déjà l'union
  des classes ; l'impôt vient de `tax.by_asset_class.get(cls, 0.0)` (garde `.get`).
- Pour chaque `cd` de `drift.drifts` (déjà triées par `|drift_pp|`) : `direction = "alléger" si
  delta_eur < 0 sinon "renforcer"` ; `latent_tax_eur = tax.by_asset_class.get(cls, 0.0)` (annotation,
  **jamais** clé de tri) ; `liquid = LIQUIDITY[cls] == LIQUID`.
- `base_eur = drift.base_eur`. Ordre des jambes = **ordre de la dérive** (par besoin), pas par impôt.

### 3.3 L'observation CFO (étend `cfo.py`, lecture seule)
- `observe_proposal(proposal) -> CfoObservation` : `kind="proposal"`. Vide → « Aucune dérive à
  rééquilibrer. ». Sinon `top = legs[0]` (plus grosse dérive) : message « Plus grosse dérive :
  {classe} à {direction} de {|delta_eur|}€ (dérive {drift_pp}pp) », **+ annotation fiscale si
  alléger** (« alléger réaliserait ~{latent_tax_eur}€ d'impôt latent (annotation indicative) »), **+
  caveat ILLIQUIDE inline si `not liquid`**, + « (indicatif, aucune action ; l'humain décide) ».
  `metric = |top.drift_pp|`. `advisory=True`, aucun champ d'action. **Phrasing consultatif** (pas
  d'impératif « trim/add » dans les données).

### 3.4 CLI
- `patrimoine propose --data <dir> [--offline] [--root alex]` : charge groupe + prix + fx + **cible**
  (`load_target`) + **règles fiscales** (`load_tax_rules`) → `consolidate` → `compute_drift` +
  `compute_latent_tax` → `compute_proposal` → écrit **`cfo_proposal.json`** (nom distinct de
  `proposal.json` de l'optimiseur) + rapport texte + `observe_proposal`. Réutilise les loaders
  existants (aucun `load_*` nouveau).

### 3.5 Tests, fixture & CI
- Sur le groupe synthétique enrichi (cost_basis) + `target.yaml` : dérives real_estate +54.69pp
  (over, delta −131 800), equity −35.44 (+85 400), crypto −17.55 (+42 300), cash −1.70 (+4 100) →
  **jambe de tête = real_estate à alléger** (plus grosse dérive), annotation impôt latent ~7 500 €,
  **illiquide**. Nombres à figer.
- **TDD** : `compute_proposal` (ordre = dérive ; jambe de tête real_estate/alléger ; annotation
  impôt 7 500 ; **classe cible absente des positions → pas de KeyError** via `.get`) ;
  `observe_proposal` (annotation fiscale + caveat illiquide + advisory-only) ; e2e `propose` offline.
  Zéro réseau.

## 4. Scope boundaries (hors-scope)
- **Aucun optimiseur** (c'est ②-opt), **aucun classement par impôt** (fork tranché), pas de conseil/
  action. `model.py`/`valuation.py`/`consolidate.py`/`allocation.py`/`tax.py`/`risk.py`/`optimizer.py`
  **inchangés** (④ ajoute proposal.py, étend cfo.py/cli.py).

## 5. Open questions / gates
1. Classement = **par dérive**, impôt = annotation (tranché). `latent_tax_eur` est l'impôt de la
   classe, **pas un taux** (dit dans le message).
2. Écrit `cfo_proposal.json` (distinct de l'optimiseur).
3. Jambe de tête illiquide → caveat inline garanti (testé).

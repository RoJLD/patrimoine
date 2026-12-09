# Patrimoine — marche ③ : impôt latent (indicatif)

Status: current
Date: 2026-08-10
Related:
- `2026-08-10-patrimoine-allocation-target-drift-design.md` (marche ② — le rung
  précédent) ; `2026-08-10-patrimoine-consolidation-walking-skeleton-design.md`
  (marche ① — le socle : `consolidate`, `ConsolidatedReport`, `value_position`,
  `effective_ownership`, `CfoObservation`, `Position.cost_basis`, `Entity.fiscal_regime`).
- `2026-08-10-platform-coverage-strategy-design.md` (<private research repo> — la carte ; ③ = 3ᵉ
  barreau de la maturity ladder du bloc Patrimoine).

---

## 1. Contexte / problème

Marches ① (consolidation) et ② (allocation) sont bâties et publiées. La ladder est
① → ② → **③ fiscal** → ④ proposition CFO. Le modèle ① porte déjà
`Entity.fiscal_regime {IR, IS}` et `Position.cost_basis` (optionnel) — ③ s'appuie
dessus. Décision de cadrage (brainstorm 2026-08-10) : commencer par l'**impôt latent
typé** ; l'impôt **récurrent** (loyers/IS/dividendes) et l'**intégration Dolibarr**
sont des sous-rungs ultérieurs (§4).

Aujourd'hui : rien ne dit combien d'impôt « dort » dans les plus-values latentes, ni
quel est le patrimoine **net après impôt**.

## 2. Goal

Sur les positions consolidées, calculer l'**impôt latent** sur les plus-values non
réalisées (« si je liquidais aujourd'hui ») et le **patrimoine net après impôt**, via
une **table de taux transparente** (défauts FR, surchargeable). **Indicatif — PAS un
conseil fiscal** ; lecture-seule (invariants 5 & 11). Succès = un ordre de grandeur
honnête de l'impôt latent + du net après impôt, ce qui est simplifié étant
explicitement flaggé, testé sans réseau, sans donnée réelle commitée.

## 3. Design

### 3.1 Le modèle + la table de taux (nouveau `src/patrimoine/tax.py`)

- **`TaxRuleSet`** (pydantic) : `rates: dict[AssetClass, dict[FiscalRegime, float]]`.
  `TaxRuleSet.defaults()` porte les **défauts FR** ; `rate(asset_class, regime) -> float`
  (fallback 0.0 si absent). *Transparent, configurable — pas un moteur fiscal
  boîte-noire.*

  | classe × régime | taux défaut | note |
  |---|---|---|
  | crypto/equity × **IR** | **0.30** (PFU flat tax) | PEA simplifié (nuance ignorée) |
  | crypto/equity × **IS** | **0.25** (IS) | |
  | real_estate × **IR** | **0.362** (19 % + 17,2 %) | ⚠️ abattements durée non modélisés |
  | real_estate × **IS** | **0.25** (IS) | ⚠️ amortissements non modélisés |
  | cash × * | **0.0** | |

- Un breakdown **par position** (`LatentTax` : `instrument · asset_class · entity_id ·
  gain_eur · rate · tax_eur`) a été envisagé mais **différé** — ③ livre l'agrégat
  `TaxReport` (dont `by_entity` / `by_asset_class` / `unknown_cost_basis`) uniquement,
  pas de type par position.
- **`TaxReport`** : `gross_value_eur · latent_gain_eur · latent_tax_eur ·
  after_tax_net_worth_eur · by_entity: dict[str,float] · by_asset_class:
  dict[AssetClass,float] · unknown_cost_basis: list[str]`.

**Micro-décision (tranchée) :** `Position.cost_basis` = **coût d'acquisition TOTAL en
EUR** de la ligne (sinon `None` = inconnu → flaggé, exclu du gain).

### 3.2 Le calcul (`compute_latent_tax(group, root_id, source, fx, rules, net_worth_eur) -> TaxReport`)

- Marche le graphe comme ① : pour chaque entité `e`, `w = effective_ownership(group,
  root_id, e.id)` ; pour chaque position `p` de `e` : `value = value_position(p,
  source, fx)`. Si `p.cost_basis is None` → `unknown_cost_basis.append(p.instrument)`,
  continue. Sinon `gain = value − p.cost_basis` ; `rate = rules.rate(p.asset_class,
  e.fiscal_regime)` ; `tax = max(0.0, gain) * rate`. Accumule **pondéré à la
  quote-part** : `gross_value += w*value`, `latent_gain += w*gain`, `latent_tax +=
  w*tax`, et dans `by_entity[e.id]` / `by_asset_class[p.asset_class]` (la tax).
- **Perte (gain < 0) → tax 0** (`max(0, gain)`) — pas de compensation modélisée.
- `after_tax_net_worth_eur = net_worth_eur − latent_tax_eur` (le `net_worth_eur` vient
  de `consolidate` de ①, passé par l'appelant).

### 3.3 L'observation CFO fiscale (étend `src/patrimoine/cfo.py`, lecture seule)

- `observe_tax(tax: TaxReport) -> CfoObservation` : `kind="tax"` ; message = « Impôt
  latent indicatif ~{latent_tax_eur:,.0f} € → net après impôt ~{after_tax:,.0f} €
  (indicatif, pas un conseil fiscal) » (+ « N positions sans prix d'acquisition,
  exclues » si `unknown_cost_basis`) ; `metric = latent_tax_eur`. `advisory=True`,
  **aucun champ d'action** — contrat lecture-seule identique.

### 3.4 Ingestion + CLI

- **Loader** : `load_tax_rules(path) -> TaxRuleSet` — `data/tax_rules.yaml` est
  **optionnel** : absent → `TaxRuleSet.defaults()` ; présent → défauts **surchargés**
  par les entrées du fichier.
- **CLI** : nouveau sous-commande `patrimoine tax --data <dir> [--offline] [--root robin]` :
  charge groupe + prix + fx + règles → `consolidate` (réutilisé) → `compute_latent_tax`
  → écrit `tax.json` + rapport texte + `observe_tax`. `consolidate`/`allocate`
  inchangés.

### 3.5 Tests, fixture & CI

- **Fixture** : **enrichir** `tests/fixtures/group.yaml` avec des `cost_basis`
  (additif — ①/② l'ignorent, leurs e2e restent verts, à re-vérifier). Valeurs →
  nombres propres : BTC 20 000 (gain 10 000, IR 30 % = 3 000) · CW8 1 500 (gain 500 =
  150) · cash 20 000 (gain 0) · AAPL 6 000 (gain 3 000, IS 25 % = 750) · APPT 250 000
  (gain 50 000, IS 25 % = 12 500 **×0,60 = 7 500**). **Total impôt latent = 11 400 € ;
  net après impôt = 151 000 − 11 400 = 139 600 €.**
- **TDD** : `TaxRuleSet` défauts + override + `rate()` fallback ; `compute_latent_tax`
  (nombres connus ; cost_basis absent → flaggé ; perte → tax 0) ; `observe_tax`
  advisory-only ; e2e `tax` offline (nombres de `tax.json`). **Zéro réseau.** La CI
  existante (ruff + pytest) couvre le nouveau code.

### 3.6 Alternatives considérées

- **Impôt récurrent typé** (loyers SCI / IS holding / dividendes) — rejeté comme
  départ : suppose des flux déclarés ; moins immédiat qu'un latent sur un patrimoine
  de positions. **Sous-rung ultérieur.**
- **Intégration Dolibarr** — rejetée comme départ : lourde (setup + saisie compta) ;
  c'est le « Dolibarr entre ici » de la stratégie, **sous-rung** quand la compta réelle
  existe.

## 4. Scope boundaries (hors-scope)

- Impôt **récurrent** (loyers/IS/dividendes) · **Dolibarr** · compensation/report de
  **pertes** · **abattements durée** immo · nuance **PEA** · **IFI** (impôt fortune) ·
  **transmission/succession** (Dim 5 / marche ④+) · **optimisation fiscale** · tout
  **conseil / action / provisioning** (**jamais** — indicatif seulement, invariant 5).
- `consolidate.py` / `model.py` / `valuation.py` / `allocation.py` restent **inchangés**
  (③ ajoute `tax.py`, étend `cfo.py`/`loader.py`/`cli.py`).

## 5. Open questions / gates

1. `cost_basis` = coût total EUR de la ligne (tranché ; `None` = inconnu → flaggé).
2. Table de taux = défauts FR **surchargeable** via `data/tax_rules.yaml` optionnel
   (tranché). Les défauts sont des **ordres de grandeur transparents**, pas la loi
   fiscale exhaustive.
3. Le résultat est **indicatif** ; toute décision fiscale réelle reste humaine
   (invariant 5). Le rapport et l'observation le disent explicitement.

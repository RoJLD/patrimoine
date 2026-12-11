# Patrimoine — tranche ① : consolidation (le squelette qui marche)

Status: current
Date: 2026-08-10
Related:
- `2026-08-10-platform-coverage-strategy-design.md` (E5 = le squelette qui marche ;
  entité #0 ; les 11 invariants ; les ports canoniques ; la *maturity ladder* du
  bloc Patrimoine).

> **Emplacement.** Design record écrit côté `<private research repo>/docs/specs` faute de repo
> `patrimoine` existant ; il **voyage** vers le nouveau repo `patrimoine` à sa
> création (Task 1 du plan) — précédent = le spec d'extraction d'un projet privé. Perso
> `<owner e-mail>`, commit local, aucun push sans consentement.

---

## 1. Contexte / problème

La stratégie de couverture (2026-08-10) dérive — par la logique des gates, non par
décret — que **le seul nouveau bloc gated-ouvert = Patrimoine perso (entité #0)**, et
que le 1ᵉʳ incrément doit être le **« squelette qui marche » (E5)** : une tranche
verticale *mince* à travers toutes les couches, pour valider l'architecture
bout-en-bout tôt plutôt qu'en big-bang.

Décisions de cadrage (brainstorm 2026-08-10) :
- **Entité #0 = une personne + holding + SCI** (cas multi-entités ; exemple inventé dans le dépôt) → le squelette
  valide le **graphe récursif** tout de suite.
- **1ᵉʳ job = consolidation / visibilité**, puis allocation → fiscal → proposition
  CFO, *dans cet ordre* (la *maturity ladder* du bloc — fractal de la stratégie).

Aujourd'hui : **greenfield** — aucun outil ne donne le bilan consolidé du groupe en
un seul endroit ; aucun module patrimoine/wealth n'existe dans le workspace.

## 2. Goal

Un **CLI** qui charge le groupe (le propriétaire → holding → SCI), **valorise** ses positions
(crypto live + titres + immo/cash), produit le **bilan consolidé** (avec élimination
des inter-co) ventilé **par entité / classe d'actif / palier de liquidité**, et émet
**UNE observation CFO en lecture seule**. Mince, bout-en-bout, couture propre — il
pose le **repo de référence** du spine multi-entités et **instancie pour de vrai** les
ports canoniques de la stratégie. Succès = voir son **patrimoine net consolidé
honnêtement**, avec un code **testé sans réseau** et des **données perso jamais
commitées**.

## 3. Design

Charpente = **Approche 1** (repo dédié, substrat typé, OSS lourd différé), retenue
parmi 3 (§3.8).

### 3.1 Le repo + le garde-fou données

- **Nouveau repo `patrimoine`** (nom provisoire ; renommable `wealth-os` s'il devient
  le spine complet). Identité perso `<owner e-mail>`, **licence propriétaire/privée**.
- **Dépendance L0** : `quant-marketdata` (valorisation crypto live) via pin git-URL.
  `honest-*` **pas** ajouté en ① (aucune inférence — *activate-when-real*).
- **Garde-fou données de 1ʳᵉ classe** (invariant 11 / gouvernance) : **le CODE est
  commité, les POSITIONS RÉELLES ne le sont JAMAIS**. Les montants/comptes vivent dans
  un `data/` **git-ignoré** (ou `$PATRIMOINE_DATA`), comme le cache funding / les
  secrets env-only. Le repo ne contient que du code + des **fixtures synthétiques**.

### 3.2 Le modèle de domaine (les ports canoniques, instanciés)

Types typés (pydantic) — la **graine du graphe financier** (Dim. 6) :

- **`Entity`** : `id` · `name` · `kind` {PERSONNE_PHYSIQUE, HOLDING, SCI} ·
  `fiscal_regime` {IR, IS} · `currency`. → port **`Entité`**
- **`Ownership`** : `parent_id` → `child_id` · `pct` (le propriétaire 100 % holding ; holding
  X % SCI). → arêtes de détention
- **`Account`** : `id` · `entity_id` · `kind` {CTO, PEA, CRYPTO_WALLET, BANK,
  REAL_ESTATE, LOAN…} · `label` · `currency`
- **`Position`** : `account_id` · `instrument` · `quantity` · `cost_basis` (opt.)
- **`Liability`** : `entity_id`/compte · `amount` (prêts ; impôt latent → plus tard)
- **`ValuationSource`** (Protocol **injectable**) : `instrument → valeur`. → port
  **`Source-de-données`** (aucun réseau en test)
- **Le store typé** (positions + valuations chargées) = port **`Ledger`** — la source
  de vérité locale.

### 3.3 Valorisation & consolidation (le cœur)

- **Valorisation par type**, tout ramené en **EUR** via un taux de change injectable :
  crypto = **live via quant-marketdata** (fetcher injectable ; test = canned) · titres
  CTO/PEA = une **source de prix OSS/gratuite légère** (injectable) · immo SCI =
  **valeur saisie** (dernière estimation) · cash = nominal.
- **Consolidation** : bilan par entité = Σ(positions valorisées) + cash − passifs.
  Puis **groupe** = somme des entités **avec élimination des inter-co** — la
  « participation holding→SCI » est un actif chez la holding égal à sa **quote-part
  des capitaux propres de la SCI** → **on l'élimine** (sinon double comptage, la SCI
  étant déjà consolidée). Consolidation **à la quote-part** (`pct`).
- **Sorties** : patrimoine net consolidé + ventilations **par entité · par classe
  d'actif · par palier de liquidité**.

### 3.4 Ingestion (les sources)

- Entités / comptes / positions chargés depuis des **fichiers typés** (YAML/CSV) dans
  le `data/` git-ignoré → **validés** dans le modèle pydantic (fail-loud sur invalide).
- Valorisations via les **sources injectables** (crypto live ; titres via source ;
  immo/cash saisis).
- **Zéro réseau en test** : fixtures synthétiques + fetchers injectables (discipline
  exp08x / un projet privé).

### 3.5 La coiffe CFO (lecture seule)

- **UNE observation consultative** sur le consolidé — p.ex. **concentration** (plus
  gros actif en % du patrimoine net), **liquidité** (% liquide vs illiquide), ou
  **dérive vs une alloc-cible déclarée**. Typée **`CfoObservation`** (le port
  `Décision/proposition`, mince). **Jamais un ordre / un acte** — l'humain exerce
  (invariants 5 & 11). Fait toucher au squelette *toute* la stack, jusqu'à la
  proposition.

### 3.6 Sortie / présentation

- Un **CLI** `patrimoine consolidate` : charge le groupe → valorise → consolide →
  **rapport typé** (texte + JSON). Un **dashboard visuel** (style artifact) = marche
  ultérieure, hors squelette.

### 3.7 Tests & CI

- **TDD**, unitaires : conversion de valorisation · bilan par entité · **maths
  d'élimination inter-co** · ventilations (entité/classe/liquidité) · l'observation
  CFO. Fixtures = un **groupe synthétique 3-entités**. Sources injectables → **pas de
  réseau**. CI pytest simple + ruff (miroir de projets privés).

### 3.8 Alternatives considérées

- **Approche 2 (OSS-compta d'abord, Dolibarr/ERPNext backend)** — rejetée *comme
  départ* : ancre dans la vraie compta mais setup + saisie en amont épaississent le
  squelette (anti-« walking skeleton »). **Conservée pour la marche ③ fiscal**.
- **Approche 3 (module dans <private research repo>)** — rejetée : mélange **données
  perso/fiscales sensibles** dans le repo *recherche* et contredit les coutures
  fund⟂research⟂wealth qu'on vient d'établir.
- **Kùzu / graph-DB d'emblée** (convergence GitNexus, Dim. 6) — rejeté *comme
  départ* : modèle typé d'abord ; Kùzu entre quand il **gagne** (directionnel).

## 4. Scope boundaries (hors-scope)

- **Allocation / optimisation** (marche ②) · **fiscal / Dolibarr / IS-IR** (marche
  ③) · toute proposition CFO qui **agit** / ordre / provisioning (**jamais** —
  invariant 5).
- **Kùzu / graph-DB** (différé ; modèle typé d'abord).
- **Sync live banque/broker** / agrégation (plus tard ; CSV/saisie en ①).
- **Multi-tenant au-delà du groupe unique** (gardé *possible* par le modèle, **pas
  bâti**).
- **Historique / performance temporelle** (① = **snapshot ponctuel** ; séries dans une
  marche ultérieure).
- Ce doc **ne construit rien** ; il précède le plan. L'écriture (repo, code) est le
  cycle `writing-plans` → implémentation.

## 5. Open questions / gates

1. **Nom du repo** : `patrimoine` (défaut) vs `wealth-os` (cadrage « spine »). Tranché
   au plan / à la création du repo.
2. **Source de prix titres OSS légère** : laquelle précisément (ex. une API gratuite
   vs un import de cotations) — à choisir au plan, derrière le Protocol `ValuationSource`
   (donc swappable).
3. **Structure de détention réelle** (pct propriétaire→holding, holding→SCI ; régimes IR/IS ;
   comptes) = **données réelles**, saisies dans `data/` git-ignoré, hors du repo.
4. **Cadence de valorisation immo** (dernière estimation manuelle ; rafraîchie quand ?)
   — décision d'usage, pas de code.
5. **Emplacement du spec** : écrit ici (<private research repo>) ; **voyage** vers le repo
   `patrimoine` à sa création (Task 1 du plan).

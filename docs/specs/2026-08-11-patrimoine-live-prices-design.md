# Patrimoine — infra : valorisation live (crypto spot + titres EOD), provenance honnête

Status: current
Date: 2026-08-11
Related: `2026-08-10-patrimoine-consolidation-walking-skeleton-design.md` (§valuation : `Money`,
`PriceSource`, `CompositePriceSource`, `sources/crypto.py`). Conçu par le workflow de design + revue
adversariale opus (**honest_ok=FALSE au départ** — provenance qui ment, sur-claim « live »).
Forks tranchés par le propriétaire : **spot épinglé + fail-loud si indisponible** ; **fail-loud si
mappé-mais-N/D + provenance par-instrument**. Tous les findings intégrés.

## 1. Contexte / problème
Tout est aujourd'hui valorisé en **prix manuels** (offline). On veut router des instruments choisis
vers une source **live** — MAIS la revue adversariale a bloqué la version naïve : elle **mentait sur
la fraîcheur** (comptait « live » un prix manuel périmé). Ce barreau ne change **aucun rapport ni
aucune métrique CFO** — il change **comment** les rapports existants obtiennent leurs prix.

## 2. Goal
Composer, SOUS les prix manuels (fallback), des sources live pour les instruments **explicitement
routés** — avec une **provenance par-instrument honnête** (quelle source a VRAIMENT répondu) et un
**fail-loud** quand un instrument routé vers du live est indisponible. **Zéro réseau en test**
(fetchers injectables). Honnêteté : titres = **clôture EOD/différée** (pas « live ») ; crypto =
**mid spot d'une venue nommée** ou **indisponible (fail-loud)**, jamais un mid perp présenté comme
spot.

## 3. Design

### 3.1 Contrat d'erreur (la clé d'honnêteté — dans `valuation.py`)
- Nouvelle exception **`PriceUnavailable`** (≠ `KeyError`). Sémantique :
  - **non-mappé** → `KeyError` → le composite **retombe** sur le manuel (correct, attendu).
  - **mappé-mais-indisponible/N-D** → `PriceUnavailable` → **PROPAGE** (fail-loud). *Jamais* servir un
    prix manuel périmé comme s'il était frais.

### 3.2 Provenance (`ProvenanceSource` — CLI-only, dans `valuation.py`)
- `ProvenanceSource(children: list[tuple[str, PriceSource]])` : essaie chaque enfant dans l'ordre ;
  `KeyError` → enfant suivant ; `PriceUnavailable` → propage ; **enregistre par-instrument** le nom
  de l'enfant qui a **réellement** résolu (`.provenance: dict[str, str]`). La provenance vient donc
  de la **résolution réelle**, PAS du routing déclaré (le finding « N live / M manual » qui mentait).

### 3.3 Sources live (injectables — zéro réseau en test)
- **`sources/securities.py` — `StooqSecuritiesSource`** : routing `{instrument: StooqRoute(symbol,
  currency)}` + `fetch_csv: Callable[[str], str]` injecté (défaut = urllib réel). `unit_price` :
  non-routé → `KeyError` ; routé → `fetch_csv(symbol)` → **parse par NOM de colonne** (header CSV),
  `f=` épinglé ; corps throttle/HTML/vide/illisible → **`PriceUnavailable`** (fail-loud, pas
  IndexError) ; ligne `N/D` → `PriceUnavailable`. Retourne `Money(close, currency)`. **Cadré
  clôture EOD/différée** (pas « live »).
- **`sources/crypto.py` — `QuantMarketDataSpotSource`** (ajouté à côté de l'injectable existant) :
  routing `{instrument: SpotRoute(venue, symbol)}` + `spot_quote: Callable[[str, str], Money | None]`
  injecté. `unit_price` : non-routé → `KeyError` ; routé → `spot_quote(venue, symbol)` ; `None` (l'API
  ne peut pas produire un **spot** canonique) → **`PriceUnavailable`** (fail-loud, pas de substitution
  d'un mid perp/non-spot). Le fetcher réel construit un client **public SANS clé** (read-only
  structurel) ; ⚠️ **le chemin réseau réel n'est PAS validé en CI** (dépend de l'API quant-marketdata
  v0.2.0) — il est fail-loud par construction, un run réel (le propriétaire) le confirme.
- **`ImportError` de l'extra manquant** levé **à la construction** du fetcher (pas différé dans la
  closure) → un run live-crypto sans l'extra `live` échoue immédiatement, pas en plein consolidate.

### 3.4 Assemblage + CLI (`_build_source`)
- Loader `load_sources(path) -> SourceRoutes` (`data/sources.yaml` **optionnel** : `securities:
  {AAPL: {symbol: AAPL.US, currency: USD}}`, `crypto: {BTC: {venue: X, symbol: BTC/USDT}}`).
- `_build_source(data, offline, *, securities_fetch=None, crypto_quote=None) -> PriceSource` :
  `offline` **ou** pas de `sources.yaml` → `load_prices` seul (manuel). Sinon →
  `ProvenanceSource([("crypto", QuantMarketDataSpotSource...), ("securities", StooqSecuritiesSource
  ...), ("manuel", DictPriceSource(manual))])`. Les fetchers réels par défaut ; **injectés en test**.
- **Sweep** : les branches `consolidate`/`allocate`/`tax`/`propose` remplacent `source = prices` par
  `source = _build_source(data, args.offline)`. `--offline` reste le défaut sûr, byte-identique au
  comportement actuel. La provenance est imprimée quand non-offline.

### 3.5 Tests & CI (zéro réseau)
- `PriceUnavailable` propagation ; `ProvenanceSource` (routé→live+provenance ; non-routé→manuel ;
  mappé-mais-N/D→`PriceUnavailable`) ; `StooqSecuritiesSource` (parse OK par header ; corps
  HTML/vide→`PriceUnavailable`) ; `QuantMarketDataSpotSource` (spot OK ; `None`→`PriceUnavailable`) ;
  `_build_source(offline=True)` == manuel ; e2e non-offline avec **fetchers injectés** (aucun réseau).
  Les e2e existants (--offline) restent verts.

## 4. Scope boundaries (hors-scope)
- **Aucun nouveau rapport ni métrique CFO** ; `cfo.py`/`consolidate.py`/`model.py`/`allocation.py`/
  `tax.py`/`risk.py`/`optimizer.py`/`proposal.py` **inchangés** (n'ajoute que valuation.py extensions
  + sources/* + loader + cli sweep). Pas de profondeur de carnet/slippage (mid top-of-book seulement,
  flaggé). Pas de temps-réel titres (EOD). Le **chemin réseau réel crypto** dépend de l'API réelle,
  non validé en CI.

## 5. Open questions / gates
1. Erreur : **KeyError = non-mappé (fallback OK)** vs **`PriceUnavailable` = mappé-mais-indisponible
   (fail-loud)** (tranché).
2. Crypto : **mid spot venue nommée, sinon fail-loud** (tranché) ; client public keyless.
3. Provenance depuis la **résolution réelle**, par-instrument (tranché).
4. Titres = **EOD/différé**, pas « live » (dit dans la provenance/README).

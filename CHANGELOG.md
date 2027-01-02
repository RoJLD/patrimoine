# Changelog

All notable changes to Patrimoine. Dates are ISO; the repo has no release tag yet.

## Unreleased

### Added

- Patrimoine's look, « Titre » (`web/look.css`, `web/look.json`): the wine red of an engraved share certificate and the ochre of its
  stamp, by day and by night, with a face for the titles kept beside the app. The name and the tabs sit in a bar.
- The Bilan opens on the net worth in full, its change over a year, its curve, what it is made of and the accounts (`web/overview.js`).
  The first start says what to do and shows an invented example beside the form.
- The « DeFi » tab (`wi-patrimoine-defi-page`): allow the reading, name a public address, read on a click. It shows each position, how far it is
  from a liquidation, and which accounts already hold the same crypto. Nothing of it enters the balance sheet.
- Morpho's lending markets and vaults are read too, once asked for (`wi-patrimoine-defi-protocols`, `defi-set` with `protocols`): its API then
  learns the addresses. A token without a price is shown as unknown, and the total says it is not complete. Not tried on a real address.
- The engine reads Aave v3 positions from a public address (`wi-patrimoine-defi-read`, verbs `defi`, `defi-set` and `defi-read`): supplied,
  borrowed, rates, health factor. Off by default, outside the balance sheet, and no page yet. Not tried on a real address.
- Each exchange with another app is asked once, on the page, and can be cut in « Réglages : les échanges avec vos autres apps »
  (`wi-patrimoine-app-links`): Budget's months, the shares, the crypto-assets and the cash. The answers are in `~/.brain/app-links.json`.
- The gain of each crypto sale, by the lines of form 2086, on the « Réserve, retraite, impôts » tab: purchases and sales are entered
  (engine verbs `crypto-sales`, `crypto-add`, `crypto-remove`; file `crypto_sales.yaml` v1). Not covered: an exchange with a cash
  adjustment, cryptos received as a gift or earned.
- The « Réserve, retraite, impôts » tab (engine verbs `personal` and `personal-set`, file `personal.yaml`
  v1): the cash at hand in months of expenses against the target you choose; the legal age and the quarters left, by the rules read on
  2027-01-02; the income entered last year with its tax box, and the forms your accounts may call for. It files nothing and advises
  nothing. The boxes are those of the 2026 forms: to be read again when the 2027 ones are out.
- The « Risque » tab, `patrimoine exposure` and the verb `exposure` (`GET /api/exposure`): shares, cryptos and real money in a fund added
  up, the largest lines, what declared shocks would take from the net worth, the volatility and the limits
  (`wi-patrimoine-global-risk`). `risk_model.yaml` may hold `correlations` and `scenarios`.
- A debt may say the asset class it moves with (`asset_class`, as ETH borrowed), and stablecoins have their own class, `stablecoin`.
- The asset class `fund`, for real money paid into a fund. Counted as illiquid, taxed by convention as a security.
- « Épargne constatée, selon Budget » on the Revenus et objectifs page (`wi-patrimoine-budget-savings`): the months the budget app
  writes in the common folder, and their average beside what each goal asks per month.
- The crypto-assets and the cash of the CTO and PEA accounts are told to the other apps too (`wi-patrimoine-avoirs-feed`), in
  `patrimoine/shared/personal/patrimoine/avoirs.json` of the common folder. `positions.json` does not change.
- A person's PEA has its own latent tax (`wi-patrimoine-pea-tax`): on the whole plan, 18.6 % from its fifth anniversary on, 31.4 % before.
  « Préciser un PEA » on the Comptes page asks the day it was opened and the total paid in (engine verb `account-set`).
- « Impôt latent indicatif » on the Bilan page (engine verb `tax`): each rate, what it bears on and what was assumed.
- The page says that a new version is out, with what is new and « Mettre à jour et relancer », when the app is not linked to the hub.
- « Importer un relevé » on the Comptes page (`wi-patrimoine-imports`, engine verb `import-read`, `POST /api/import-read`): a bank's or a
  broker's OFX or CSV file, reviewed line by line, then merged into the day's snapshot. Nothing is written before that, and the
  file is not kept. A snapshot's line may now hold the title's `isin`. Tried on invented files alone.
- `patrimoine legal-text <file>` reads a saved article of a tax code or BOFiP document: its number, the articles it cites and the
  default rates that rest on them (`patrimoine.legal`, moved from Vision's `fiscal_fr`). Information, never advice.
- `patrimoine tax` names the articles behind each rate it used, in the terminal and in `tax.json` (`rates`).

### Changed

- **The app opens faster** (`wi-patrimoine-fast-open`). Its server keeps the engine loaded instead of starting a Python process for each
  answer, and the Bilan is shown as soon as its own figures are there, without waiting for what the other tabs' forms need. The
  first start asks for nothing more than the accounts. An answer never waits for a second engine to load when the first is free.
- **Nothing is exchanged with Budget and Valeur contre cours until you say yes.** A common folder (`HUB_DATA`) was enough before. Aqueduc's
  prices keep their own setting, « Qui collecte les cours ? ».
- The kit is 0.114.0 (0.61.1 before) and comes from its public repo, app-kit: `node setup.mjs --apply` needs no address any more. On a
  computer already set up, `update` still asks the former address, which does not have this version. Once: `node tools/app.mjs copy`,
  `node tools/app.mjs stop`, `git pull`, then `node setup.mjs --apply`. Later updates work as before.
- The copies of the data now go to `~/.brain/app-copies/patrimoine/`, outside the app's folder. Those made before stay in
  `data/backups/` until you delete them.
- An app not linked to the hub asks GitHub for a new version when it starts, then once a day. It sends nothing of your data, and
  takes nothing by itself: `node tools/app.mjs update` says what is new.
- The default rate of an individual on securities, digital assets and other assets is 31.4 %, where it was 30 %: the social levies
  went to 18.6 % with the social security act for 2026. The latent tax of `tax` and `propose` rises with it. Real estate stays at
  36.2 %. A rate in `tax_rules.yaml` is kept.
- A currency's rate is now the ECB's reference rate, where `fx.yaml` was the only one: `fx.yaml` serves a currency the ECB lacks, or while
  it does not answer (`wi-patrimoine-fx-auto`). Totals with lines in dollars move with it. Each rate shows its source and its day.
- The Python extra `live` is gone, with quant-marketdata, numpy and pandas (about 100 MB): the readers come with the app and need nothing
  more.
- A read of prices may take four minutes, not one: the first file of a Euronext city is long to come. The page shows meanwhile.
- The kit is 0.61.1 (0.59.0 before). The service worker also keeps the kit's new page scripts (`ui/words.js`, `ui/gestures.js`),
  which the pages do not use yet; nothing changes on the screen. On a computer already set up,
  `node tools/app.mjs update --apply` takes it.
- The kit is 0.59.0: on a phone, tabs wrap onto a second line, where the last ones could be hidden past the edge. On a computer
  already set up, `node tools/app.mjs update --apply` takes it.
- With the kit 0.54.1, after an update, the page is all new, where the browser could keep part of the old one for hours. The
  first opening after this update can still show the old page.
- With the kit 0.54.0 (0.47.1 before), the server refuses a request over 32 MiB before reading it, a write sent by another
  site, and a visitor's address it cannot trust. On a computer already set up, `node tools/app.mjs update --apply` takes it.
- The copies of the data (`data/backups/`) are readable by their owner alone on Linux and macOS, the ones made before
  too once a `tools/app.mjs` command has run. Linking to a hub that has no file for this computer says which one to write.
- The data itself (`data/`, the data home) is closed to the machine's other users the same way, once the app starts or a command runs.
- `.github/dependabot.yml`: a weekly pull request for the Python libraries and the CI's actions.

### Fixed
- The safety reserve counts the cash already entered before the first snapshot, as the Bilan does; the crypto forms refuse zero
  before sending.
- `patrimoine tax` reads the latest snapshot: it read `group.yaml` alone, so it found no tax on what the pages had entered. Cash without
  a cost is no longer listed among the lines whose cost is missing.
- A price typed for an instrument held in two accounts no longer writes a snapshot the pages cannot read (one instrument at two
  prices): both accounts take the latest price, and a snapshot that would still have two is refused before it is written.
- One line without a price no longer hides the whole balance (`wi-patrimoine-missing-price`): the line is named with the reason and
  the totals are marked incomplete. A snapshot is still refused, and names every line without a price.
- Cryptos have a price (`wi-patrimoine-crypto-live-path`): the reader always answered nothing. It reads Binance, in the pair's
  own currency (`BTC/EUR`).
- `node setup.mjs --apply` run again on Windows after a new kit left the former kit's code in `node_modules`, and the server stopped at its
  start: the installer looked at the lockfile alone. It now installs the dependencies each time.
- Changing a line from the page no longer erases what it cost (`wi-patrimoine-cost-kept`): kept with the quantity, reduced in
  proportion after a sale, asked for after a purchase. The form has a field for it, and the lines show it.
- The page loads the kit's `hubui-forms.js` (tables and forms, a file of their own since kit 0.34.0): with a current
  kit, the page stopped at « La page n'a pas pu se construire ». Checked by `tests/web/pages.spec.ts`.

### Added
- An instrument's price source is chosen on the Comptes page (`wi-patrimoine-source-choice`, engine verb `source-set`), where
  `sources.yaml` was written by hand. The price found shows at once, and an ISIN mistyped is refused. A file already written keeps working.
- « Actualiser aux cours du jour » on the Bilan (`wi-patrimoine-refresh`, engine verb `snapshot-refresh`, `POST /api/snapshot-refresh`): today's
  snapshot, from the latest one, with the prices and rates of now. The typed prices stay, and a silent source's last price too, named.
- The Bilan lists every price and rate it rests on, with its source and its day, the lines without one first.
- The shares held in a CTO or a PEA are told to the owner's other apps in the common folder `HUB_DATA` names, for Valeur contre cours
  (`wi-patrimoine-vcc-source`): quantity and unit cost, no account name. The file stays on this computer; without the folder nothing changes.
- A first start from the page: with nothing entered yet, it asks for a name and a first account, where every request failed on
  a missing `group.yaml`. The Comptes tab adds the next accounts (engine verb `account-add`, `POST /api/account-add`).
  `prices.yaml` and `fx.yaml` may be missing, and a balance in euros needs no price. Entries found without their `group.yaml`
  are still an error, never a first start.
- Closing prices from Euronext without a key (`wi-patrimoine-euronext-closes`): Paris, Amsterdam, Brussels and Lisbon, by ISIN
  (`venue: euronext` in `sources.yaml`), read by Patrimoine itself or taken from Aqueduc. Stooq stays the default venue.
- The prices can come from Aqueduc, the grand ETL (`wi-patrimoine-etl-prices`): a setting on the Comptes page, off by default. When the
  ETL is silent or lacks an instrument, Patrimoine asks its own sources, and the page says why. The ETL is told public
  symbols alone, never a quantity or an amount. Nothing writes that file yet: until then the setting changes nothing.
- Installation without the hub: `setup.mjs` takes the kit `kit.json` names (`kit_commit`) and makes `.venv`, then
  `tools/app.mjs` opens, updates (the data home copied first, a failed update undone), links to the hub and unlinks,
  the data where it is. The engine's runner takes that `.venv` when `PATRIMOINE_PYTHON` is not set.
- The four pages (`wi-patrimoine-pages`): Bilan, Comptes, Immobilier, Revenus et objectifs, one document of the hub
  kit's declarative page (`web/pages.js`, drawn by `hubui.page`; `web/index.html` and `web/app.js` now the app's
  own) and the runtime its panels call over the API. The forms enter an account line, a property's value, a loan,
  an income record and a goal; every panel reads again after a write.
- Engine verbs for the pages: `accounts` (the entities, accounts and the latest snapshot's lines valued at 100 %,
  no price source called), `income-add`, `goal-set` and `loan-set` (each checked against its format and written
  atomically), and `snapshot-add`'s `merge: true` (an account's lines merged into the date's snapshot, the other
  lines kept at their frozen prices). Their routes: `GET /api/accounts`, `POST /api/income-add`, `/api/goal-set`,
  `/api/loan-set`. Tests: `tests/test_entries.py`, `tests/web/pages.spec.ts` (GitHub's CI), `tests/pages.test.ts`
  (the kit's reader, the hub's local CI).
- Removals: `income-remove` (the record named by what it says: format income v1 has no id), `goal-remove` and
  `loan-remove` (by id), their `POST` routes, and the pages' « Supprimer » forms, which ask the browser's
  confirmation first. `income` lists every record entered (`records`); the page is built again after each write, so
  its choices follow what was added or removed.
- The app's static files (the page, `pages.js`, the kit's `ui/`) are served `Cache-Control: no-cache` (`src/app.ts`,
  around the kit's static server): an update reaches the browser instead of a heuristically cached copy.
- The app's server (`wi-patrimoine-kit-adopt`): the hub kit's web template adopted with `hub.ps1 new -Installed`, its
  files installed and git-ignored (`kit.json` and `.gitignore`'s kit block, the hub's ADR-099); `GET /api/health` and
  one route per engine verb (`/api/summary`, `history`, `allocation`, `loans`, `income`, `goals`, `POST
  /api/snapshot-add`), each running `python -m patrimoine api <verb>` and giving its JSON back (`src/app.ts`,
  `src/server/`); query flags checked before the engine runs, its failures answered 502, 503 or 504. Tests on Node's
  own runner (`tests/server/`, run by GitHub's CI) and on the kit's Vitest (`tests/app.test.ts`, the hub's local CI).
- The v1 design (`docs/specs/2026-12-09-patrimoine-app-v1-design.md`) and its ADR, from the owner's answers of
  2026-12-09: net worth and its evolution, allocation, real estate with its loans, income and goals; a hub kit web
  app calling this engine; the kit git-ignored and real data outside the repo.
- The project's own brain (`brain project new`, 2026-12-09): `CLAUDE.md`, `boundary.yaml`, `config.json`, the
  backlog graph (`notes/graph`), the decision log (`notes/decisions.md`), the journal (`notes/journal.md`), the
  Claude Code rendering (`.claude-plugin/`, `plugins/`, `AGENTS.md`) and the test harness (`tests/conftest.py`).
- `Group.root_ids()` and `Group.default_root()`: the entities nobody owns, and the one root of the ownership graph.
- CI writes `reports/ruff.sarif`, `reports/junit.xml` and `reports/coverage.xml` (coverage floor 80 %).

- The v1 engine (`spec-patrimoine-app-v1` §6): the data home outside the repo (`--data` optional:
  `PATRIMOINE_DATA`, else `<BRAIN_HOME>/app-data/patrimoine`); dated snapshots with frozen prices
  (`snapshots/<date>.yaml`) and the net worth's history; the consolidated split by currency (`by_currency`); loans
  with a constant-payment schedule and the principal left becoming a liability; income by month and goals' gaps;
  `patrimoine api <verb>` and `python -m patrimoine`. Four versioned formats (`docs/formats.md`) with their fixtures.

### Changed
- `patrimoine api` reports a failure on one line on stderr (`patrimoine api <verb>: <what>`, a validation error's
  fields named) and exits 2, never with a traceback: the line the app shows.
- A consolidation asks its price source once per instrument (a live source is no longer fetched twice).
- `propose` and `optimize` are worded as gaps to the declared target, never as advice: a leg's `direction` is
  `au-dessus de la cible` or `sous la cible` (was `alléger` or `renforcer`), the headline names the gap and says
  « pas un conseil, aucun ordre ».
- LICENSE: all rights reserved, without « confidential » (the repo is public; no licence is granted).
- `--root` is optional on `consolidate`, `allocate`, `tax`, `risk` and `propose`: it defaults to the group's one
  root (the entity no other entity owns) and fails loud when the group has several.
- The built-in example group and the test fixtures use an invented owner (`alex`) and an invented property
  (`APPT_A`); the repo is public and names no one.

### Removed
- From `docs/`: the owner's e-mail address, home folders, a private repo's name and the claim that the example group
  was real. The git history before this change still holds them (backlog `wi-patrimoine-history-scrub`).

## 2026-08-11 and before

The CLI as built before the brain: consolidation (multi-entity, inter-co elimination), allocation drift, indicative
latent tax, declared risk guardrails, the declarative risk-budget optimizer, the rebalancing proposal and live price
routing with provenance (Stooq EOD close for securities, a pinned spot venue for crypto). See `docs/specs/`.

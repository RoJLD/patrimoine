# patrimoine

`patrimoine` is a multi-entity personal-wealth consolidation tool: it ingests
per-source position snapshots across accounts, entities, and asset classes
(bank, brokerage, crypto, real estate, ...) and consolidates them into a
single point-in-time net-worth view. Real financial positions are never
committed to this repository — they live under a git-ignored `data/`
directory (see `.gitignore`), so the codebase and its history stay free of
personal financial data. Run a consolidation with:

```bash
patrimoine consolidate --data <dir> --offline
```

`--data` is optional: without it, the data home is `$PATRIMOINE_DATA`, else `<BRAIN_HOME>/app-data/patrimoine`
(`BRAIN_HOME` else `~/.brain`), a folder outside the repo (`src/patrimoine/datahome.py`, `wi-patrimoine-data-home`).

`--root` names the entity to consolidate from; without it, the group's one root (the entity no other entity owns)
is used, and a group with several roots fails loud. The other commands (`allocate`, `tax`, `risk`, `exposure`, `optimize`,
`propose`) read the same `--data` folder; `patrimoine <command> --help` lists their options. Every figure they print
is a computation from the data and the targets you declare: Patrimoine never trades, never moves money and gives no
investment advice.

`tax` names, for each rate it used, the articles it rests on (`rates` in `tax.json`) and the day the default rates were
last compared with the law; a rate of your own (`tax_rules.yaml`) claims none. The default rates are orders of magnitude,
compared on 2027-01-02: 31.4 % on securities and digital assets (12.8 % of tax and, since the social security act for 2026,
18.6 % of social levies), 36.2 % on real estate (the levies there stay at 17.2 %), 25 % for a company.

A person's PEA is taxed as a whole: what it is worth, cash included, less what was paid in, at 18.6 % from its fifth anniversary
on and 31.4 % before. Its opening day and the total paid in are asked on the Comptes page (« Préciser un PEA »); without them, the
higher rate and the lines' costs serve, and the result says so. `pea_after_5_years` in `tax_rules.yaml` sets a rate of your own. Left
out: the lower levies on gains made before 2018 and the early withdrawals the law exempts. `tax`, like the Bilan page's « Impôt
latent indicatif », reads the latest snapshot at its frozen prices, or `group.yaml` at today's prices when there is none.

`patrimoine legal-text <file>` reads a tax text you saved yourself, the text of an article (`.txt`) or a document of the
administration's doctrine, BOFiP (`.html`): its number, its paragraphs, the articles it cites, and the default rates that
rest on them. `--since` gives the day that version takes effect, which is never guessed from a publication date. It reads
no network, ships no text and says nothing about your own case.

## The app (v1, in progress)

The engine side of v1 is merged (snapshots and history, the split by currency, loans, income and goals, the
JSON API below). The hub kit's web app is adopted (`wi-patrimoine-kit-adopt`, merged in #5): its Node server answers one route per
verb and calls the engine (« The app's server » below). The pages are in (`wi-patrimoine-pages`, « The pages »
below), and so are the file imports (« Importing a file »).

Patrimoine is becoming a personal-wealth app in the spirit of Finary: net worth and its evolution, allocation,
real estate with its loans, income and goals, on a hub kit web app that calls this engine. The design is
`docs/specs/2026-12-09-patrimoine-app-v1-design.md`; the board is `notes/kanban_graph.md`.

## The JSON API (for the app's server)

`patrimoine api <verb>` (or `python -m patrimoine api <verb>`) prints one JSON document; the app's server calls it
and computes nothing itself (`src/patrimoine/api.py`, `wi-patrimoine-api`, merged in #3, `spec-patrimoine-app-v1`):

| Verb | What |
|---|---|
| `summary` | the latest snapshot at its frozen prices (else today's `group.yaml` priced now): net worth, assets, liabilities, by entity, asset class, liquidity and currency, each price's source and date |
| `history` | one point per snapshot: date, net worth, assets, liabilities (`wi-patrimoine-history`) |
| `allocation` | the weights by asset class, currency and liquidity, and the gaps to `target.yaml` |
| `exposure` | the whole risk: shares, cryptos and real money in a fund added up, the largest lines, what declared shocks would take from the net worth, the volatility when it is declared, the limits of `limits.yaml` (« The whole risk » below) |
| `loans` | each loan's payment, principal left and end (`--schedule`: every payment) (`wi-patrimoine-loans`) |
| `income` | income received by month, kind and entity (`wi-patrimoine-income-goals`), and every record as entered (`records`) |
| `goals` | each goal's gap and the constant monthly amount or rate that would close it: arithmetic, not a forecast; `savings`, what the budget app says was saved each month, and the average of the last six complete months |
| `accounts` | the group's entities and accounts, each account's lines in the latest snapshot at their frozen prices and its value in EUR at 100 %; never calls a price source (`wi-patrimoine-pages`) |
| `personal` | for the root person: the cash of its bank accounts (the latest snapshot, else `group.yaml`) in months of expenses and the gap to the owner's own target, the legal retirement age and the quarters left, and what the return on last year's income needs (boxes, forms, accounts). Arithmetic and a list, never advice, nothing filed |
| `crypto-sales` | for the root person: the gain of each crypto sale by the lines of form 2086 (the price less its fees, less the price's share of what the whole portfolio cost), and each year's total with its box. No exchange with a cash adjustment, no crypto received as a gift or earned |
| `collect` | who collects the prices (`mode`), whether Aqueduc's file is used or why not, the instruments each one serves, and each instrument's source (`instruments`); never calls a price source |
| `defi` | the DeFi settings (`enabled`, the wallets) and the last reading kept; asks nobody (« DeFi positions » below) |
| `tax` | the latent tax of the latest snapshot: the total, each rate with the gain it bears on, the articles and what was assumed (`lines`), and the lines without a cost (`unknown_cost_basis`) |
| `import-read` | reads `{account_id, content, statement?, date?}`, a bank's or a broker's file in base64, and says what it would change in that account: `rows`, or `why` it is not read. It writes nothing (« Importing a file » below) |
| `snapshot-add` | reads `{date?, lines?, liabilities?, merge?}` on stdin and writes `snapshots/<date>.yaml`, priced now where a line gives no price; with `merge: true`, the lines are merged into the snapshot the date starts from (below) |
| `snapshot-refresh` | writes today's snapshot from the latest one: each line with a price source at the price of now (`refreshed`), and today's rates. A typed price stays, with its date; so does the last price of a source that is silent, named in `kept`. Nothing is written when no source answers |
| `account-add` | reads one account `{entity_id, label, kind, currency?}` and adds it to `group.yaml`; in a data folder where nothing was entered yet, `{owner, label, kind, currency?}` makes the file, with that person as its one entity. The engine gives the ids |
| `account-set` | reads `{id, opened?, contributions?}` and writes them on that PEA in `group.yaml`: the day it was opened and the euros paid in since. What is not named is kept, `null` removes it; another kind of account is refused |
| `income-add` | reads one income record `{date, entity_id, kind, amount, currency?, label?}` and appends it to `income.yaml` |
| `goal-set` | reads one goal `{id, label, target_net_worth_eur, by}` and adds it to `goals.yaml`, or replaces the goal of the same id |
| `loan-set` | reads one loan `{id, entity_id, label, principal, annual_rate, months, start, currency?}` and adds it to `loans.yaml`, or replaces the loan of the same id |
| `income-remove` | reads one income record as `income` lists it in `records` and removes the first record of `income.yaml` with the same date, entity, kind, amount, currency and label (a record has no id) |
| `source-set` | reads `{instrument, venue, symbol?, currency?}`, the price source of an instrument already entered: `binance`, `euronext`, `stooq`, or `venue: null` for none. It checks the code (an ISIN's check digit too), writes the entry in `sources.yaml` and asks its price once: `price`, or the `reason` it has none for now |
| `defi-set` | reads `{enabled?, wallet?: {address, label?, chains?}, remove?: address, rpc?: {chain: url or null}}` and writes `defi.yaml` |
| `defi-read` | reads the wallets' positions now, from public nodes, and keeps them in `cache/defi.json`. Refused while `enabled` is false and with `--offline` |
| `collect-set` | reads `{mode}`, `own` or `delegated`, writes `collect.yaml` and tells the ETL which public references to collect (`told`: whether the common folder took it) |
| `personal-set` | reads any of `{monthly_expenses_eur, reserve_months, birth_date, quarters, quarters_on}` and writes them to `personal.yaml`; `null` clears one, a field not given stays |
| `crypto-add` | reads `{kind, date, amount_eur, fees_eur?, portfolio_eur?, label?}`, a `purchase` or a `sale`, and appends it to `crypto_sales.yaml`; a sale says what all the cryptos were worth just before it (`portfolio_eur`) |
| `crypto-remove` | reads `{id}` and removes that purchase or sale; the sales after it are computed again |
| `goal-remove`, `loan-remove` | read `{id}` and remove that goal or loan; the snapshots that froze a loan's liability keep it |

**Who collects the prices** (`wi-patrimoine-etl-prices`): Patrimoine itself, unless `collect.yaml` says `delegated` (the form
« Qui collecte les cours ? » of the Comptes page). It then reads the file Aqueduc writes in the common folder that
the variable `HUB_DATA` names, and asks its own sources for each instrument the file lacks, or for all of them when it is
missing, too old or unreadable. A price from the ETL is named « ETL (its source) » and keeps the day it is of. The files:
`docs/formats.md`. Nothing is sent to anyone, and `--offline` keeps the manual prices alone, as before.

**The shares told to the other apps** (`wi-patrimoine-vcc-source`): once the owner allows it, `snapshot-add` and
`accounts` keep `patrimoine/shared/personal/patrimoine/positions.json` up to date in the folder the apps share: each share held in a CTO or a PEA, its
quantity and what one cost, for Valeur contre cours. Beside it, `avoirs.json` tells the crypto-assets and the cash waiting in the
CTO and PEA accounts (`wi-patrimoine-avoirs-feed`). No account name, no owner, no amount in the bank. The files stay on
this computer, readable by their owner alone (`docs/formats.md`). Without a yes nothing is written and nothing changes,
and a folder tried with `--data` is never told.

**Each exchange with another app is asked once** (`wi-patrimoine-app-links`): the months of Budget read, the shares given, the
crypto-assets and the cash given are three questions, each with its own « Autoriser » and « Refuser ». The page asks the first
on Revenus et objectifs and the two others on Comptes, once there is an account; « Réglages : les échanges avec vos autres
apps », at the bottom, shows each answer and cuts it. No answer is a no. After a yes the files are written at once, in the folder
the answers name; after a no they are erased. The answers are kept by the app kit in `~/.brain/app-links.json` (`BRAIN_HOME`
names another folder), one file for all the apps of this account, which the engine reads before each write and each read
(`src/patrimoine/links.py`, the kit's own copy). `HUB_DATA` alone allows nothing any more; it serves for Aqueduc's prices
as before. It is an agreement between the apps, not a lock: another program of the same account can open these files.

Options: `--data`, `--root`, `--offline`, `--at YYYY-MM-DD` (the day of the computation). The files it reads and
writes are versioned formats (`docs/formats.md`). A write checks its body against its format's model (an unknown
entity, a rate given in percent, a zero amount are refused) and writes the whole file atomically; a file of a newer
format is refused, never overwritten. A failure prints one line on stderr, `patrimoine api <verb>: <what>` (a
validation error names its fields), and exits 2: never a traceback.

**A merge** (`snapshot-add` with `merge: true`, what an account's form sends) starts from the snapshot of the date
itself, else the latest one before it, else the group's positions priced now. Each given line replaces the line of
the same account and instrument (a new one is appended; a quantity of 0 removes it) and keeps what the line cost
(`cost_basis`, the whole line's, in euros) when it does not give it: unchanged with the quantity, reduced in proportion after
a sale. When more is held than before, the merge asks for the new cost instead of losing it; `null` says it is unknown, and a
cash balance needs none. Every other line keeps its
frozen price, source and price date, and the snapshot keeps its base's liabilities. So updating one account never
re-prices the others: their price date says how old each figure is.

## The whole risk

`patrimoine exposure` and the « Risque » tab answer one question: what would a fall of the markets cost, everything added up
(`wi-patrimoine-global-risk`)? Both show the figures of the latest snapshot, else of `group.yaml` priced now.

- **Exposure**: the shares, the cryptos and the fund together, as a share of the assets and of the net worth, and the five largest
  lines, an instrument held in several accounts counted once.
- **Shocks**: each takes a share of each class it names. A debt in euros stays whole, so the loss is set against the net worth; a debt that moves
  with a class, as ETH borrowed, falls with it once its `asset_class` says so (`docs/formats.md`). A collateral's forced sale is not modelled. A class
  held that a shock says nothing of is named. Until you declare yours, round ones are used: shares −40 %, cryptos −75 %, stablecoins −10 %, real estate
  −20 %, a fund lost whole, and all at once. Nobody estimated them, and they are no forecast.
- **Volatility** over a year, and each class's part in it, once `vols` gives a figure for every class held. Two classes without a declared
  correlation have their risks added up, so a silence never lowers the risk shown.

Money really paid into a fund is a line of the class `fund`, at the value the owner enters. A fund run on paper holds no money: do
not enter it. There is no value at risk here, as no price history is read. Your own assumptions go in `risk_model.yaml` (`docs/formats.md`).

## Importing a file

On the Comptes page, « Importer un relevé » reads a file downloaded from a bank or a broker (`wi-patrimoine-imports`). The
file goes to the engine on this computer, which keeps no copy of it. Each line is shown beside the account's own, with what
changes; the owner corrects or unticks it, and only the ticked ones are saved, merged into the day's snapshot as above.

- **OFX** (1.x and 2.x): each bank account's ledger balance; an investment account's positions and cash.
- **CSV**, by its column titles in French or English, whatever the separator and the decimal sign. With a quantity per title: what is
  held (name, ISIN or ticker, price, currency, unit cost). With dated operations: the balance after the latest one, or
  the one written above them. The operations themselves are not kept, and a balance the file does not say is asked, never added up.
- **Not read**: a PDF, an Excel workbook (save it as CSV), a list of orders. The panel says why, and shows the titles it saw.

A title is the owner's line of the same ISIN (kept on the line, or in its price source), else of the same code, else of the
same name. One the file no longer has is shown and stays unless ticked. A purchase whose cost the file does not say asks for
it. The reading rests on the formats' own rules, tried on invented files: no bank's real file has been tested here.

## DeFi positions

`wi-patrimoine-defi-read`, `wi-patrimoine-defi-protocols`, `wi-patrimoine-defi-page`, in the « DeFi » tab. From a public address, on
Ethereum, Base, Arbitrum, Optimism and Polygon, Patrimoine reads:

- **Aave v3** (main market), unless you leave it out: what is supplied and borrowed, yearly rates, health factor, and by how much the whole
  collateral can fall, the debt not moving, before a liquidation;
- **Morpho**, once you ask for it: the same for each lending market, each with its own debt and its own liquidation, and what your shares
  of each vault are worth.

```bash
echo '{"enabled": true, "wallet": {"address": "0x…", "label": "Exemple", "chains": ["ethereum", "base"]}}' | patrimoine api defi-set
echo '{"protocols": ["aave-v3", "morpho"]}' | patrimoine api defi-set   # aave-v3 alone by default
echo '{}' | patrimoine api defi-read     # asks, now
patrimoine api defi                      # the last reading, asks nobody
```

- **What it shows to others.** It is off until you turn it on, and asks only when `defi-read` is called. A node asked learns your public
  address and your IP address, and can link the wallets read together. The default nodes are PublicNode's, without key or account; its
  terms could not be read on 2027-01-02: read them first, or name your own node (`rpc`). With `morpho`, Morpho's own API
  (`api.morpho.org`, without key or account) learns them too: no contract lists what an address holds there. Its documentation states a limit of
  requests and no terms.
- **What it never does.** It takes no private key and no recovery phrase, connects no wallet, signs and sends nothing.
- **What it does not count.** The positions are outside the balance sheet and the snapshots: a crypto typed by hand may be the same money.
  The tab names, token by token, the accounts that hold the same one (WETH is ETH there), and adds nothing up with them.
  Not read: rewards paid in another token, other protocols, tokens merely held, Aave's other markets.
- **Where a figure comes from.** The contracts, all at one block. Two exceptions, both Morpho's API: the list of the markets and vaults, and a
  vault's yearly rate, which is what it earned over the last seven days (`rate_basis`). A position its API does not list is not seen.
- **Values.** Aave's oracle's, in dollars, turned into euros at the day's rate. A Morpho collateral is worth what its market's own oracle says,
  the one that decides a liquidation. A token that Aave does not list has no value here: it is shown as unknown, left out of the total, and
  the reading is not `complete`.
- **When it refuses.** A node of another chain, a contract that refuses, Aave lines that do not add up to Aave's own totals within 1 %. What
  fails is named in `faults` and hides nothing else.

Tried on an invented node and an invented API; no real address was read yet. Morpho's market arithmetic was compared with its own npm package
on 300 invented markets: the same amounts, to the smallest unit.

## The app's server

The hub kit's web template is adopted into this repo, its files **installed, never committed** (the hub's ADR-099):
the kit has its own public repo, [app-kit](https://github.com/RoJLD/app-kit). `kit.json` (`"files": "installed"`) is the one kit file
tracked; the block between `# >>> hub kit` and `# <<< hub kit` in `.gitignore`, written by `hub.ps1 new` and
`adopt`, keeps every other kit file out of git. The app's own code is `src/app.ts` (its routes on the kit's Hono
server), `src/server/api.ts` (the routes, no framework) and `src/server/engine.ts` (the engine's runner).

Each route gives back as it is the JSON of `python -m patrimoine api <verb>`; the server computes nothing. The engine is kept
loaded (`src/patrimoine/worker.py`): one Python process from the server's start, three at most while a page asks for several
verbs, each answering one request at a time; the others stop after a minute without a request, all of them with the server:

| Route | Engine |
|---|---|
| `GET /api/health` | none: `{"ok": true, "app": "patrimoine"}`, the hub's health check |
| `GET /api/summary`, `/api/history`, `/api/allocation`, `/api/exposure`, `/api/loans`, `/api/income`, `/api/goals`, `/api/accounts`, `/api/collect`, `/api/tax`, `/api/personal`, `/api/crypto-sales`, `/api/defi` | the verb of the same name |
| `POST /api/import-read`, `/api/snapshot-add`, `/api/snapshot-refresh`, `/api/account-add`, `/api/account-set`, `/api/income-add`, `/api/goal-set`, `/api/loan-set`, `/api/income-remove`, `/api/goal-remove`, `/api/loan-remove`, `/api/collect-set`, `/api/source-set`, `/api/personal-set`, `/api/crypto-add`, `/api/crypto-remove`, `/api/defi-set`, `/api/defi-read` | the write of the same name, the body (a JSON object, 1 MiB at most) on its stdin |

Every other GET answered without a `Cache-Control` (the page, `pages.js`, the kit's `ui/` files) is sent
`no-cache` by `src/app.ts`: the browser asks again and gets the new file after an update, instead of a copy its
heuristic cache kept. The API keeps its `no-store`.

Query parameters, each passed as the verb's flag: `at` (`YYYY-MM-DD`), `root` (an entity id), `offline` and
`schedule` (`1`/`true` or `0`/`false`); any other is refused (400) before the engine runs, and so is a wrong method
(405, with `Allow`). The engine's failure is loud: 503 when it cannot start, 502 when it fails (its last error line)
or answers no JSON, 504 past four minutes. The engine runs from this repo (`src/` first on `PYTHONPATH`, UTF-8 both ways)
with `PATRIMOINE_PYTHON` (else the `.venv` `setup.mjs` made, else `python`, `python3` off Windows) and reads the data home itself (`PATRIMOINE_DATA`,
else `<BRAIN_HOME>/app-data/patrimoine`): never the repo.

On this PC (the owner's steps; the hub's commands run in the hub's checkout):

```powershell
.\hub.ps1 adopt patrimoine -Apply      # lays the kit's files and the web kit's copy here, git-ignored
.\install.ps1 -Apply                    # in this repo: Node, pnpm, the dependencies, the server's bundle, the icons
.\hub.ps1 launch patrimoine             # the server on 127.0.0.1, its port in the hub's manifest
```

Without the hub, on a computer with Node 24, pnpm, Python 3.12 and git:

```bash
node setup.mjs            # the plan
node setup.mjs --apply    # the kit, .venv, the dependencies and, on Windows, the icons
node tools/app.mjs open
```

`kit.json` names the kit's commit (`kit_commit`), taken into `data/kit`, out of git. `tools/app.mjs` then has `status`,
`open`, `stop`, `copy`, `update` (the data copied first; a failed one goes back, code and data), `link --hub <folder>`
and `unlink`; the last three are plans until `--apply`. Linked or not, the data stays in its home above. The copies are in
`~/.brain/app-copies/patrimoine/` (`HUB_APP_COPIES` names another folder), on the same disk: they undo a mistake, they do not
replace a backup. A copy goes after 14 days; those made before 2026-12-29 stay in `data/backups/` until you delete them. Without
the hub, the app asks GitHub for a new version when it starts, then once a day, and takes nothing by itself: its page says what is
new, with a button, « Mettre à jour et relancer », on that computer. The engine runs with
`PATRIMOINE_PYTHON`, else the `.venv` `setup.mjs` made (with the price readers), else the system's Python.

Tests: `node --test "tests/server/*.spec.ts" "tests/web/*.spec.ts"` needs nothing but Node 24 and the engine's
Python (GitHub's CI runs it); with the kit laid, `pnpm lint`, `pnpm typecheck` and `pnpm coverage` run the kit's
checks, `tests/app.test.ts` and `tests/pages.test.ts`, which the hub's local CI replays as its job `kit-test`
(`.\hub.ps1 ci patrimoine`).

## The pages

The page (`web/index.html`, `web/app.js`) is one document of the hub kit's declarative page (`hubui.page`,
`ui/page.js`), written in `web/pages.js` (`web/defi.js` for the DeFi tab, `web/personal.js` and `web/crypto.js` for the last one): seven tabs whose panels are the kit's tables, charts, stat tiles and forms.
`web/import.js` draws the import's panel, which the kit's forms cannot: a file, then its lines to review.
`web/overview.js` draws the top of the Bilan and the first start's example, with `web/overview.css`. The app's colours and its titles'
face, the look « Titre », are in `web/look.css`, `web/look.json` and `web/fonts/` (Bodoni Moda, OFL 1.1); the icon takes its colour from `web/manifest.webmanifest`.
These files are the app's own, tracked although `web/` is in the kit's block (`git add -f`, the kit ADR's
extension point); every other file of `web/` stays the kit's.

| Tab | Panels |
|---|---|
| Bilan | the net worth at the latest snapshot, its change over a year and its curve, assets and debts, what it is made of by asset class, each account; the curve of every snapshot (net, assets, liabilities), never re-priced; the net by entity; the split by asset class, currency and liquidity; the gap to your declared target; the latent tax, rate by rate |
| Risque | what moves with the markets, added up; what each shock would take; each class's amount and part of the risk; the largest lines; the declared limits (« The whole risk » above) |
| DeFi | the last reading: net, the closest liquidation, each position, each token with its rate and the accounts that hold the same one; what could not be read; the settings and the wallets (« DeFi positions » above) |
| Comptes | the form for one account line (merged into the date's snapshot); the import of a bank's or a broker's file, reviewed line by line; each account's value; the form to add an account; the form for a PEA's opening day and payments; each line with its price, source and price date |
| Immobilier | the properties (the real-estate lines, with the date of their estimate); the loans (payment, payments made, principal left, end) and the principal left payment by payment; the forms to estimate a property, to add or change a loan and to remove one |
| Revenus et objectifs | income by month and kind (the root's share); the month table; the income form; every record entered and the form to remove one; each goal's gap and the constant monthly amount or growth that would close it; the forms to set a goal and to remove one |

`pages.js` also gives the runtime the panels call: each of its verbs reads the API (`GET /api/<verb>`, each engine
verb asked once per page load and shared by the panels that read it) or posts a form's body to a write; after a
write the page is built again from the engine's answers, so the forms' choices (accounts, records, goals, loans)
follow what was added or removed, and the form says what was done. A removal asks the browser's confirmation first;
« no » sends nothing. It reshapes the engine's JSON into rows (French labels, a weight shown as a percentage, a rate in
percent turned into the fraction the engine stores) and computes no figure, but for the top of the Bilan: the difference of two points and each class's share. The tab is in the address
(`/#comptes`). The first time, with nothing entered yet, the page is one form, the owner's name and a first account, beside an example with invented figures. Until an account
is filled, the Bilan shows only the total and a button to fill one. A holding, an
SCI and who owns what are still written by hand in `group.yaml`. When `group.yaml` cannot be read, or is gone while other
entries are there, the Bilan tab says what the engine answered and what the data folder needs: nothing is made over it.

## Install and test

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"     # .venv/bin/python on Linux and macOS
.venv/Scripts/python -m pytest
.venv/Scripts/ruff check src tests
node --test "tests/server/*.spec.ts" "tests/web/*.spec.ts"   # the app's server and pages: Node 24, no dependency
```

## Public repo, private data

This repository is public. Its code, tests and fixtures use an invented owner and invented holdings; real
positions, account names and amounts live only in the git-ignored `data/` folder (or a store outside the repo).
`boundary.yaml` gives every tracked file a side, and `brain check` refuses a private term in the code side.

## Live price routing

Beyond manual prices, an instrument can be routed to a live source, chosen on the Comptes page (« Choisir la source d'un
cours »: the price found shows at once) or written in the data home's `sources.yaml`. The page changes the chosen entry alone; the
file's other entries stay, its comments do not:

- **Securities** route to a venue. `euronext` (Paris, Amsterdam, Brussels, Lisbon) reads the trades Euronext
  publishes free of charge, for the owner's use: `{venue: euronext, symbol: PAR.<ISIN>}`, `AMS.`, `BRU.` or `LIS.`
  for the other cities. The price is the **last close**, with its day; a day still trading is not one.
  Its closes are kept in the data home's `cache/` until the next trading day is over.
- Without a venue, a security routes to Stooq's keyless CSV endpoint (`{symbol: AAPL.US}`), which others report
  closed since October 2026: such a title then has no price, unless Aqueduc's file has it.
- **Crypto** routes to a pinned spot pair of Binance: `{venue: binance, symbol: BTC/EUR}`. Ask for the pair in euros: a
  price in `USDT` needs a rate for `USDT`, which the ECB does not give (`fx.yaml` may).
- **Exchange rates** are the ECB's reference rates (CHF, DKK, GBP, JPY, USD), with their day, as soon as a line is not in euros.
  `fx.yaml` serves a currency it lacks, or while it does not answer. `sources.yaml` is not needed for them.

The app reads Euronext, Binance and the ECB by itself, with [Aqueduc](https://github.com/RoJLD/aqueduc)'s readers, a library
installed with it: no other app, key or account. Once Aqueduc itself collects (the setting on the Comptes page), its file comes
first, and these readers serve what it lacks. They ask from this computer, for the personal use of the person who runs the app:
Binance's and Euronext's prices are not to be passed on, nor used commercially. The sites see the references asked for (`BTC/EUR`;
for Euronext, the city alone), never a quantity or an amount. What was read is kept in the data home's `cache/`: five
minutes for a crypto, one hour for a rate. When a site is silent, its last price serves for a week, with its own date.

Running any command without `--offline` prints per-instrument
**provenance** (which source actually priced each instrument: `Binance`,
`Euronext`, `securities` for Stooq, or `manuel`). An instrument that is mapped in `sources.yaml`
but whose live source cannot produce a price has none: it never
falls back to the typed value. The balance still shows, without that line: the line is named with the reason, and the totals are
marked incomplete (`consolidate`, `allocate`, and the page's Bilan, which lists every price and rate used with its source and
date). A snapshot, `tax`, `risk` and `propose` refuse instead, naming the lines: a total short of a line is never kept. Only *unmapped* instruments
fall through to the manual `prices.yaml` (a balance in euros, `EUR`, needs no line there).

## Backlog and decisions

The project's backlog, decisions and journal live in its own brain (`notes/`): `notes/kanban_graph.md` is the
generated board, `notes/decisions.md` the decision log (ADR), `notes/journal.md` the journal. They are edited
through the `brain` command (`CLAUDE.md`), never by hand, and hold no personal data.

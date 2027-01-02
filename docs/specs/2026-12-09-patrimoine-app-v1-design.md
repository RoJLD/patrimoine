# Patrimoine v1 — a Finary-like app on the existing engine

Status: active (the owner's answers PA-1 to PA-7, 2026-12-09; their ADR of that day in `notes/decisions.md`).
Spec node: `spec-patrimoine-app-v1`.

## 1. Goal

One place that shows everything an owner holds, directly or through entities: the net worth today and month
by month, its split (asset class, entity, currency), the property with its loan, the income received and the goals
set. It shows and computes; it never trades, never moves money and gives no investment advice. Every figure carries its
source and its date; a source that fails fails loud.

## 2. Scope of v1 (PA-1)

| Part | What v1 shows |
|---|---|
| Net worth and its evolution | the consolidated balance (assets, liabilities, net) at the latest snapshot; the series of every snapshot (net, assets, liabilities), never re-priced with today's prices |
| Allocation | by asset class, entity, currency and liquidity tier; the drift against the declared target (existing) |
| Real estate with its loans | a property's value entered with its date; a loan's amortisation schedule (constant payment) and the principal left at any date, which becomes the liability of the snapshot |
| Income, dividends and goals | income received (dividend, rent, interest, other) by month and entity; a goal (a net worth by a date) with the gap and the constant monthly growth it implies, as arithmetic |

`optimize` and `propose` stay (PA-7), worded as gaps to the owner's own declared target: euros per asset class, the
latent tax as an annotation, no order, no product named.

## 3. How data comes in (PA-2)

1. **Manual snapshots**: a form per account (quantities or a balance, a date). The snapshot freezes each line's price,
   currency, source and price date at capture, so history never changes when prices move.
2. **Prices**: the grand ETL's `etl/prix/titre` first when it publishes an instrument; otherwise the instrument's mapped
   live source (Stooq end-of-day close for securities, a pinned spot venue for crypto); otherwise the manual
   `prices.yaml`. A mapped source that cannot price fails loud: no silent fallback to a stale value. The ETL is not
   publishing yet (`wi-patrimoine-etl-prices` waits on it).
3. **VCC (the owner's portfolio tool) over the hub's bus**: its retained portfolio state (a topic already in the bus
   registry, named in the data folder's config) gives the positions of the accounts it manages; Patrimoine never reads its store. VCC does not
   publish it yet: its side is an item of VCC's backlog.
4. **File imports**: a bank CSV or OFX export, a broker statement, parsed into a snapshot the owner reviews before it is
   saved; one parser per format, invented samples in the tests.

No bank aggregator: its account and keys would be the owner's to open; no credential is ever typed by an agent.

## 4. Form and stack (PA-3)

- The hub kit's web template is adopted into this repo (`hub.ps1 new` with this folder as its root): a Node server with
  the kit's accounts, store, bus and PWA, on this PC first.
- The server calls the Python engine, `python -m patrimoine api <verb> --data <dir>`, JSON on stdout (and on stdin for a
  write); since 2027-01-02 by a few processes kept loaded (`src/patrimoine/worker.py`), no longer one per request. The engine stays the one place the figures are computed, with its tests.
- The pages: **Bilan** (net worth, its curve, the split), **Comptes** (the snapshot form, imports), **Immobilier** (the
  property and its loan), **Revenus et objectifs**. A Claude artifact face may come later over the same server.

## 5. What stays private (PA-4, PA-5, PA-6)

- The repo is public. The kit (its own public repo, app-kit, since 2026-12-29) is **installed** by `setup.mjs` or the hub and
  git-ignored: none of its files is published. GitHub's CI tests the engine and the app's own code; the parts bound to
  the kit run in the hub's local CI.
- Real data live in a store **outside the repo**: `PATRIMOINE_DATA`, else `<BRAIN_HOME>/app-data/patrimoine` (the
  brain's class `app-data`: confidential, sealed backups). `--data` still names any folder (the tests' fixtures).
- The licence is all rights reserved (PA-5). The git history before 2026-12-09 is left as is (PA-6); new commits use
  the noreply address.

## 6. Engine additions (Python)

| Module | What |
|---|---|
| `datahome` | the data folder: `--data`, else `PATRIMOINE_DATA`, else `<BRAIN_HOME>/app-data/patrimoine` (`BRAIN_HOME` else `~/.brain`) |
| `snapshots` | `Snapshot(date, lines, liabilities)`; a line is a position with its frozen `price`, `currency`, `price_source`, `price_date`; `snapshots/<date>.yaml`; `history()` gives the consolidated series |
| `loans` | `Loan(id, entity_id, label, principal, annual_rate, months, start, currency)`; `schedule()`, `remaining(at)`; a snapshot's loan liabilities derived from them |
| allocation by currency | the consolidated split by the currency of each line's price |
| `income`, `goals` | income records and their monthly totals; a goal's gap and implied monthly growth |
| `api` | the JSON verbs the server calls: `summary`, `history`, `allocation`, `loans`, `income`, `goals`, `snapshot-add`; for the pages (2026-12-10, their two ADRs of that day in `notes/decisions.md`): `accounts`, `income-add`, `goal-set`, `loan-set`, `income-remove`, `goal-remove`, `loan-remove`, and `snapshot-add`'s `merge` (an account's form) |

Formats persisted on disk (snapshots, loans, income, goals) are one-way doors: each gets its version field (`v: 1`) and
its fixtures under `fixtures/formats/`.

## 7. Order of work

1. Licence wording; `optimize` and `propose` worded as gaps.
2. The data home; dated snapshots and the history; allocation by currency.
3. Loans; income and goals.
4. The JSON API.
5. The kit adopted (the hub's manifest in the kit's repo), the kit git-ignored, the server and the pages.
6. Imports (CSV, OFX); the VCC source over the bus; the grand ETL's prices (each waits on its other side).

## 8. Out of scope for v1

Orders, transfers, tax returns, any advice; a bank aggregator; stress tests, a 12-month cash plan, physical risk,
inheritance views (the card's V100); the line-by-line analysis of shares (VCC).

# Formats and versions

Every file this project writes and reads back (a configuration, a state file, a cache, an export, a message) is a
format, listed below with its version. The rule is tolerant readers, strict writers:

- a reader keeps what it does not know (a note, the file kept as written) and reads an older version as it was
  written;
- a writer writes only what it knows, and a version field (`v`) says which;
- a file of a higher version than the reader knows is refused, never overwritten;
- a format that moves (a field removed, a type narrowed, a new required field) is a minor version, with its migration
  and the fixtures of its older version, `fixtures/formats/<format>/v<N>/older.*`, which the tests read
  (`tests/conftest.py`, `old_formats`); an optional field added is a patch.

| Format | Where | Version | Unknown field or key (read mode) | Higher `v` |
|---|---|---|---|---|
| snapshot | `<data>/snapshots/<date>.yaml` | `v: 1` (`patrimoine.snapshots.Snapshot`) | kept on read (`extra=allow`) | refused (`FormatTooNew`), never overwritten |
| loans | `<data>/loans.yaml` | `v: 1` (`patrimoine.loans.Loan`) | kept on read | refused |
| income | `<data>/income.yaml` | `v: 1` (`patrimoine.income.IncomeRecord`) | kept on read | refused |
| goals | `<data>/goals.yaml` | `v: 1` (`patrimoine.income.Goal`) | kept on read | refused |
| personal | `<data>/personal.yaml` | `v: 1` (`patrimoine.personal.Personal`: `monthly_expenses_eur`, `reserve_months`, `birth_date`, `quarters`, `quarters_on`, each optional) | kept on read and on write | refused, never overwritten |
| crypto-sales | `<data>/crypto_sales.yaml` | `v: 1` (`patrimoine.crypto_sales.CryptoOperation`: `id`, `entity_id`, `date`, `kind` `purchase` or `sale`, `amount_eur`, and for a sale `portfolio_eur`, `fees_eur`) | kept on read and on write | refused, never overwritten |
| collect | `<data>/collect.yaml` | `v: 1` (`patrimoine.collect`: `mode`, `own` or `delegated`) | kept on read and on write | refused, never overwritten |
| defi | `<data>/defi.yaml` | `v: 1` (`patrimoine.defi.config.DefiConfig`) | kept on read and on write | refused, never overwritten |

The snapshots, their history and the loans are `wi-patrimoine-history` and `wi-patrimoine-loans`; income and goals
`wi-patrimoine-income-goals` (`spec-patrimoine-app-v1` §6), all four merged in #3. `<data>` is the data home (`patrimoine.datahome`): `--data`, else `PATRIMOINE_DATA`, else
`<BRAIN_HOME>/app-data/patrimoine`, outside the repo. The older inputs (`group.yaml`, `prices.yaml`, `fx.yaml`,
`sources.yaml`, `target.yaml`, `limits.yaml`, `risk_model.yaml`, `tax_rules.yaml`) carry no version yet: they are
read as they are, and the CLI writes `report.json` and the other `*.json` outputs into the data folder. The app's
server writes none of these files itself: its `POST /api/snapshot-add` passes the body to the engine's `snapshot-add`,
which writes the snapshot (`wi-patrimoine-kit-adopt`, #5).

The pages' forms (`wi-patrimoine-pages`) write through the engine too: `account-add` (one account added to `group.yaml`,
which the first one makes; the file still has no version), `snapshot-add` (an account's lines merged into
a date's snapshot), `income-add` (one record appended to `income.yaml`), `goal-set` and `loan-set` (one entry added
to `goals.yaml` or `loans.yaml`, or the one of the same `id` replaced; `patrimoine.entries`), and the removals
`income-remove` (the first record with the same date, entity, kind, amount, currency and label: income v1 has no
id), `goal-remove` and `loan-remove` (by `id`). Each checks its entry
against its format's model, writes `v: 1` and the whole file atomically, and keeps the other entries as they were
written, their unknown keys included; the file's YAML comments are not kept. A file of a higher `v` is refused, never
overwritten. No format changed: no field was added.

`risk_model.yaml` may have two more keys beside `vols`, both optional (`patrimoine.exposure`; `optimize` reads `vols` alone):

```yaml
vols: {equity: 0.18, crypto: 0.60, fund: 0.10, cash: 0.0}      # over a year, 0.18 is 18 %
correlations: {equity/crypto: 0.5}                            # a pair left out: risks added up
scenarios:                                                    # yours replace the default ones, all of them
  - {id: crash, label: "Krach", shocks: {equity: -0.5, crypto: -0.8}}
```

An asset class may be `fund`, real money paid into a fund, or `stablecoin`, a token that follows a currency. A version from before
2027-01-02 refuses a file that has one. A liability of `group.yaml` or of a snapshot may have `asset_class` (optional): the class its
value moves with, `crypto` for ETH borrowed, with its `amount` in euros at the day's price. Without it, the debt is a fixed sum, as before.

One file tells the owner's other apps which shares are held (`patrimoine.positions`), `<shared folder>/patrimoine/shared/personal/patrimoine/positions.json`,
in the hub kit's feed format 1: `v`, `topic` (`patrimoine/positions`), `owner` (`patrimoine`), `usage` (`personal`),
`written_at` (UTC), `records`. Valeur contre cours reads it.

The shared folder is the one `app-links.json` names (the kit's `contracts/schemas/app-links-1.schema.json`), and each of this file,
`avoirs.json` and `mois.json` below goes through it only while the owner's answer there is yes, for its three words `from`, `to` and
`topic`: `patrimoine`, `valeur-contre-cours`, `patrimoine/positions`; `patrimoine`, `valeur-contre-cours`, `patrimoine/avoirs`; `budget`,
`patrimoine`, `budget/mois`. Patrimoine reads that file (`patrimoine.links`) and never writes it from the engine: the page's answer goes
through the kit's route `/api/app/links`. Missing, damaged, or of a newer format, it is a no.

- One record per share and account of the latest snapshot, else of `group.yaml`: `instrument`, `account_kind` (`cto` or `pea`, no
  other), `quantity` (above 0, the whole line whatever the owner's part of a holding), `ref` (its public reference in
  `sources.yaml`, when it has one), and `unit_cost` with its `currency` when `cost_basis` is known. `cost_basis` is what the
  whole line cost, in euros; `unit_cost` is that over the quantity, so `currency` is always `EUR`.
- The records are all that is held: a share not there is not held. The file is first written once there is a share, then at each
  change; it is emptied, not removed, once all are sold. It is replaced whole, readable by its owner alone (Linux and macOS).

A second file beside it, `avoirs.json` (topic `patrimoine/avoirs`, the same feed format 1), tells the crypto-assets and the cash
of the latest snapshot, at its frozen prices and rates, in euros:

- `covers`: the parts Patrimoine answers for, among `cash` and `crypto`. A part is there once a line of it was ever entered, and
  stays: with no record it means nothing is held. A part not named says nothing, and the reader keeps its own figures.
- a cash record: `kind` `cash`, `account_kind` (`cto` or `pea`), `amount`, `currency` `EUR`. A bank account is never told.
- a crypto record, one per instrument, stablecoins included, all wallets together: `kind` `crypto`, `instrument`, `quantity` (above 0), `price`,
  `currency` `EUR`, `price_date`, and `unit_cost` when every line has its cost. A wallet's cash is such a record, `instrument`
  its name.
- Without a snapshot nothing is written; when a currency has no rate the last file stays.

An account of `group.yaml` may have `opened` (a date) and `contributions` (euros, above 0), both optional and a PEA's alone: the day it
was opened and what was paid in since, for its tax (`account-set`). `tax_rules.yaml` may have `pea_after_5_years`, a rate as a fraction. A
file without them reads as it did.

The budget app's months are read from `<shared folder>/budget/shared/personal/budget/mois.json` (`patrimoine.budget`), the same feed format 1
(topic `budget/mois`, owner `budget`). A record has `month` (`2026-11`), `compartment` (`perso` or `business`; `perso` alone is used),
`currency` (`EUR`), `income`, `expenses` (positive, negative when refunds exceed them), `net` and `complete`. Transfers between the owner's own accounts are
left out by the writer. An incomplete month is shown and left out of the averages. One unusable record, or a month given twice, refuses the
file; a newer format is said, not read.

Two more files are exchanged with Aqueduc, in the common folder `HUB_DATA` names, never in the data home
(`patrimoine.collect`):

- read, `etl/shared/open/marche/cours.json` and `etl/shared/personal/marche/cours.json`, the hub kit's feed
  format 1: `v`, `topic`, `owner`, `written_at`, `usage`, `records`. A record used here has `ref`, `price` (a positive
  number), `currency`, `source`, `event_time` and `available_time` (UTC), and the contract's ids; one that lacks a key, or
  whose price is more than 7 days old, is left out alone. A file of a higher `v`, or written more than 48 hours ago, is
  not used, and Patrimoine prices by itself;
- written, `patrimoine/shared/wants/marche/cours.json`: `v`, `app`, `topic`, `written_at`, `data_class` (`private`) and
  `refs`, the public references of `sources.yaml` (`stooq:AAPL.US`, `euronext:PAR.<ISIN>`, `binance:BTC/EUR`),
  nothing else.

A security of `sources.yaml` has `symbol`, and may have `venue` (`stooq` when it is not said, or `euronext`; another word is
refused) and `currency` (`USD` for `stooq`, `EUR` for `euronext`). A file written before `venue` reads as it did.
The page (`source-set`) sets or removes one instrument's entry, in one section only, and writes the whole file again atomically: the
other entries and unknown keys stay as they were, the comments do not.

`<data>/cache/` holds what the price readers read last: `aqueduc-prices.json`, Aqueduc's own format (another version's is not read),
the prices, dates and references alone, and `aqueduc.lock`, empty, which keeps two processes from asking at once. The folder may be
deleted at any time: the sites are asked again. The older `euronext-<city>-<kind>.json` are no longer read.

A snapshot's line may have `isin` (optional): the title's own code, given by a statement whose check digit is right. The next
import finds the line by it. An older snapshot has none and reads as it did.

A file imported (`import-read`: OFX 1.x or 2.x, CSV) is another's format, read and never written: it has no version here, and no
copy of it is kept.

A snapshot's `fx` may have beside it `fx_from` (optional): for each currency, the `source` of its rate and the `date` it is of,
left out when it is not known (`fx.yaml`). An older snapshot has none and reads as it did.

`defi.yaml` (`defi-set`), readable by its owner alone (Linux and macOS), holds no private key:

```yaml
v: 1
enabled: false                 # nothing is asked while it is false
protocols: [aave-v3]           # also morpho, whose API then learns the addresses; aave-v3 alone when the key is missing
wallets:
  - {address: "0x…", label: Exemple, chains: [ethereum, base]}   # also arbitrum, optimism, polygon
rpc: {ethereum: "https://…"}   # optional: a node of your own, instead of the public one
```

`<data>/cache/defi.json` keeps the last reading, with its own `v`; another version's is not read. It goes when a wallet is removed.

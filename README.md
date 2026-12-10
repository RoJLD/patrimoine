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
is used, and a group with several roots fails loud. The other commands (`allocate`, `tax`, `risk`, `optimize`,
`propose`) read the same `--data` folder; `patrimoine <command> --help` lists their options. Every figure they print
is a computation from the data and the targets you declare: Patrimoine never trades, never moves money and gives no
investment advice.

## The app (v1, in progress)

The engine side of v1 is merged (snapshots and history, the split by currency, loans, income and goals, the
JSON API below); the hub kit's app that calls it comes next (`wi-patrimoine-kit-adopt`).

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
| `loans` | each loan's payment, principal left and end (`--schedule`: every payment) (`wi-patrimoine-loans`) |
| `income` | income received by month, kind and entity (`wi-patrimoine-income-goals`) |
| `goals` | each goal's gap and the constant monthly amount or rate that would close it: arithmetic, not a forecast |
| `snapshot-add` | reads `{date?, lines?, liabilities?}` on stdin and writes `snapshots/<date>.yaml`, priced now where a line gives no price |

Options: `--data`, `--root`, `--offline`, `--at YYYY-MM-DD` (the day of the computation). The files it reads and
writes are versioned formats (`docs/formats.md`).

## Install and test

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"     # .venv/bin/python on Linux and macOS
.venv/Scripts/python -m pytest
.venv/Scripts/ruff check src tests
```

## Public repo, private data

This repository is public. Its code, tests and fixtures use an invented owner and invented holdings; real
positions, account names and amounts live only in the git-ignored `data/` folder (or a store outside the repo).
`boundary.yaml` gives every tracked file a side, and `brain check` refuses a private term in the code side.

## Live price routing

Beyond manual prices, an instrument can be routed to a live source via a
git-ignored `data/sources.yaml`:

- **Securities** route to Stooq's keyless CSV endpoint. The price served is
  the **last-available EOD / delayed close, not real-time**.
- **Crypto** routes to a pinned spot venue+symbol (e.g. `binance:BTC/USDT`).
  Live crypto quoting needs the optional `live` extra
  (`pip install -e '.[live]'`); without it, a crypto-routed instrument
  fails loud rather than silently falling back.

Running any command without `--offline` prints per-instrument
**provenance** (which source actually priced each instrument: `crypto`,
`securities`, or `manuel`). An instrument that is mapped in `sources.yaml`
but whose live source cannot produce a price **fails loud** — it never
falls back to a stale or substitute value. Only *unmapped* instruments
fall through to the manual `prices.yaml`.

## Backlog and decisions

The project's backlog, decisions and journal live in its own brain (`notes/`): `notes/kanban_graph.md` is the
generated board, `notes/decisions.md` the decision log (ADR), `notes/journal.md` the journal. They are edited
through the `brain` command (`CLAUDE.md`), never by hand, and hold no personal data.

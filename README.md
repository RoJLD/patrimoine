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

`--root` names the entity to consolidate from; without it, the group's one root (the entity no other entity owns)
is used, and a group with several roots fails loud. The other commands (`allocate`, `tax`, `risk`, `optimize`,
`propose`) read the same `--data` folder; `patrimoine <command> --help` lists their options. Every figure they print
is a computation from the data and the targets you declare: Patrimoine never trades, never moves money and gives no
investment advice.

## The app (v1, in progress)

Patrimoine is becoming a personal-wealth app in the spirit of Finary: net worth and its evolution, allocation,
real estate with its loans, income and goals, on a hub kit web app that calls this engine. The design is
`docs/specs/2026-12-09-patrimoine-app-v1-design.md`; the board is `notes/kanban_graph.md`.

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

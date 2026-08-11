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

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

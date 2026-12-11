# Changelog

All notable changes to Patrimoine. Dates are ISO; the repo has no release tag yet.

## Unreleased

### Added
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

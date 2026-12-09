# Changelog

All notable changes to Patrimoine. Dates are ISO; the repo has no release tag yet.

## Unreleased

### Added
- The project's own brain (`brain project new`, 2026-12-09): `CLAUDE.md`, `boundary.yaml`, `config.json`, the
  backlog graph (`notes/graph`), the decision log (`notes/decisions.md`), the journal (`notes/journal.md`), the
  Claude Code rendering (`.claude-plugin/`, `plugins/`, `AGENTS.md`) and the test harness (`tests/conftest.py`).
- `Group.root_ids()` and `Group.default_root()`: the entities nobody owns, and the one root of the ownership graph.
- CI writes `reports/ruff.sarif`, `reports/junit.xml` and `reports/coverage.xml` (coverage floor 80 %).

### Changed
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

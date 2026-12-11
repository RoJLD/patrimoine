<!-- Rendered by brain render from the neutral source: edit the source, then render again; never this file. -->

# Patrimoine — rules for working in this repo

This **public** repo holds Patrimoine, a personal-wealth consolidation tool (a Python CLI today, a Finary-like app
next: `docs/specs/`), and its own brain: the backlog graph (`notes/graph`), the decision log (`notes/decisions.md`), the journal (`notes/journal.md`), the
records (`records/`) and the memory notes (`memory/`). The engine is the `brain` command, installed at the tag
config.json `engine.pin` names; its Claude Code hooks reach sessions through this repo's local marketplace
(`.claude-plugin/`, `plugins/`), rendered from `source/packs.yaml` by `brain sync`.

- Backlog edits go through `brain item add|set|close|link`, journal entries through `brain journal add`, ADRs through
  `brain adr new`, questions to the owner through `brain decision ask|answer|ack`; `brain sync` regenerates the views
  and `brain check` checks (`brain refresh` does both from a worktree, `brain refresh --on-main` in the main
  checkout). The generated files (`notes/kanban_graph.md`, `notes/roadmap_graph.md`, `notes/decision_queue.md`,
  `_generated_*.yaml`, `.claude-plugin/`, `plugins/`) are never edited by hand.
- Reading goes through the read commands too, not the files: `brain item show <id>`, `brain items` (filters),
  `brain adr show <adr-id|rule-id>`, `brain spec show <spec-id> --section N`, `brain journal last [N]`.
- After a merge of the default branch into a branch, `brain refresh` regenerates the views the merge driver kept
  from one side (`.gitattributes` `merge=brain`, `brain merge-driver install --apply`), then commit.
- Every tracked file has a side in `boundary.yaml`. Code, tests and their fixtures (`src/`, `tests/`, `fixtures/`)
  name no one (an invented owner in the tests), and `brain check` refuses a private term, a secret, an e-mail
  address or a home folder in them.
- The repo is public: **no real position, account name, amount, institution of the owner's, address or home folder
  anywhere in it** (code, tests, docs, notes, records, commit messages). Examples are invented. Real data lives in
  the git-ignored `data/` (or a store outside the repo) and never leaves this machine through git.
- The app shows and computes; it never trades, never moves money and never gives personalised investment advice.
  Each price source's terms are respected; nothing scrapes behind a block. No bank-aggregator credential is ever
  typed by an agent: an aggregator API is its owner's account and key decision.
- No secret, no session transcript in this repo.

## What it produces

cli (Command-line tool), local-client (Local client), at mvp (the lifecycle's build); `brain project new` wrote this section from its typology packs (`brain typologies packs`). What they add to the rules above is the judgement no script checks; `brain item clauses <id>` lists an item's clauses of done.

### Software (pack software)

Done, after the generic sentence:

- merged by a pull request, after local verification (tests, linters)
- a test of the new behaviour wherever one can be written
- the same PR updates the README, the docs, the runbook, the CHANGELOG and the script's help for any change of its behaviour, its commands, its configuration, its setup or its data
- the modules it touches left at the standard: brain audit --diff's NEW and LEFT lines fixed
- its worktree removed and its session archived once merged and verified

One-way doors (an ADR before crossing one):

- a format persisted on disk or exchanged (a store, a registry, a contract)
- a public API or command line
- the licence of a published release

Roles:

- writer: writes the change in its worktree and opens the pull request
- reviewer: reviews the pull request against its item, its spec and its decisions

Gates by stage:

- build: the standards rows of the project's stage met (brain standards)
- launch: a release tagged from a green CI

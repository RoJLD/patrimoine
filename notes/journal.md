# Journal

One dated entry per working day, append-only: a past entry is never changed (`brain journal add --title "..."`).
Decisions go to `notes/decisions.md` (ADR, `brain adr new`), the work to the graph (`notes/graph`, board
`notes/kanban_graph.md`).

## 2026-12-09 — Patrimoine joins the hub with its own brain

- brain project new (cli, local-client; stage mvp; class floor public; personal data): the repo is public, so every
  tracked store is of class public and the DDR and memory stores stay out (ADR
  adr-2026-12-09-patrimoine-s-brain-lives-in-its-public-repo-noth).
- The engine side names no one: an invented owner (alex) and property (APPT_A); --root defaults to the group's one
  root. docs/ scrubbed of the e-mail, home folders, a private repo's name and the real-structure claim; the git
  history still holds them (wi-patrimoine-history-scrub).
- Backlog written from the code, docs/specs and tests: seven built pieces marked done with their commits, ten items
  behind (crypto live path stubbed, Stooq never run for real, no history over time, the licence, the advice boundary,
  the app's design).
- CI writes the audit's reports (ruff SARIF, JUnit, coverage XML, floor 80 %); 85 tests green locally.

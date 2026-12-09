# Decisions (ADR log)

Append-only: one dated entry per decision, never rewritten; a reversal is a new entry titled
`REVERSAL: <original title>`. `research_graph sync --write` gives each `## YYYY-MM-DD — Title` heading an ADR node
(`adr-<date>-<slug>`), and `research_graph check` fails while a heading has no node or an empty body.

## 2026-12-09 — Patrimoine's brain lives in its public repo; nothing personal is tracked, and the owner's decisions are asked in the owner's private brain

**Context.** The repo RoJLD/patrimoine is public by its owner's choice (2026-12-09: rester public, a Finary-like app).
It gets its own brain (brain project new), as Radar, Plantes and Envies did, but those repos are private. Its tree
already held, before today, the owner's e-mail, a home folder, a private repo's name and the note that the example
group was real (docs/plans, docs/specs), and the owner's first name in the code, tests and fixtures.

**Decision.** The brain is born in the repo (brain project new: cli and local-client, stage mvp, class floor public,
personal data). Every store tracked here is of class public (config.json classes: repo public); the memory and DDR
stores are confidential and never tracked here. The engine side (src, tests, fixtures, pyproject, .github) names no
one: an invented owner (Alex) and an invented group; the CLI's --root defaults to the group's one root instead of a
hard-coded id. The docs keep the history of the design, scrubbed of the e-mail, the home folders, the private repo and
the real-structure claim. The owner's choices about Patrimoine are asked as DDRs in the owner's private brain (robin-brain)
and only their outcome is written here, as ADRs without amounts. Real data stays in the git-ignored data/ (or a store
outside the repo).

**Why.** A public repo makes every tracked file public: the class of its stores is public whatever the template says,
and a DDR's context may touch money. Keeping the brain here keeps the backlog next to the code, as for the other apps,
while brain check (boundary and the engine side's public scan) refuses a private term in the code.

**Revisit if.** the owner makes the repo private, or wants the backlog itself private (then the brain moves to a
private store and this repo keeps only code)

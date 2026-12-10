# Decisions (ADR log)

Append-only: one dated entry per decision, never rewritten; a reversal is a new entry titled
`REVERSAL: <original title>`. `research_graph sync --write` gives each `## YYYY-MM-DD — Title` heading an ADR node
(`adr-<date>-<slug>`), and `research_graph check` fails while a heading has no node or an empty body.

## 2026-12-09 — Patrimoine's brain lives in its public repo; nothing personal is tracked, and the owner's decisions are asked in the owner's private brain

**Context.** The repo RoJLD/patrimoine is public by its owner's choice (2026-12-09: rester public, a Finary-like app).
It gets its own brain (brain project new), as the hub's other apps did, but their repos are private. Its tree
already held, before today, the owner's e-mail, a home folder, a private repo's name and the note that the example
group was real (docs/plans, docs/specs), and the owner's first name in the code, tests and fixtures.

**Decision.** The brain is born in the repo (brain project new: cli and local-client, stage mvp, class floor public,
personal data). Every store tracked here is of class public (config.json classes: repo public); the memory and DDR
stores are confidential and never tracked here. The engine side (src, tests, fixtures, pyproject, .github) names no
one: an invented owner (Alex) and an invented group; the CLI's --root defaults to the group's one root instead of a
hard-coded id. The docs keep the history of the design, scrubbed of the e-mail, the home folders, the private repo and
the real-structure claim. The owner's choices about Patrimoine are asked as DDRs in the owner's private brain
and only their outcome is written here, as ADRs without amounts. Real data stays in the git-ignored data/ (or a store
outside the repo).

**Why.** A public repo makes every tracked file public: the class of its stores is public whatever the template says,
and a DDR's context may touch money. Keeping the brain here keeps the backlog next to the code, as for the other apps,
while brain check (boundary and the engine side's public scan) refuses a private term in the code.

**Revisit if.** the owner makes the repo private, or wants the backlog itself private (then the brain moves to a
private store and this repo keeps only code)

## 2026-12-09 — Patrimoine v1: scope, data, form and privacy (the owner's answers of 2026-12-09)

**Context.** The owner answered PA-1 to PA-7 on 2026-12-09 (asked in the owner's private brain, as this repo is
public). The hub's definition card of 2026-12-07 planned to port the engine to TypeScript.

**Decision.** v1 shows net worth and its evolution, allocation (asset class, entity, currency, drift), real estate
with its loans, income and goals. Data come from manual snapshots with frozen prices, the grand ETL's prices first
then the mapped live sources, VCC over the hub's bus, and CSV or OFX imports; never a bank aggregator.
The app is the hub kit's web template adopted into this repo; its server calls the Python engine (JSON in and out):
the TypeScript port is not done. The kit's files are installed from the local checkout of the kit's repo and git-ignored; real
data live outside the repo (PATRIMOINE_DATA, else BRAIN_HOME app-data). The licence stays all rights reserved without
« confidential »; the history before 2026-12-09 is left as is. optimize and propose stay, worded as gaps to the
owner's declared target. The spec: docs/specs/2026-12-09-patrimoine-app-v1-design.md.

**Why.** The owner's answers, all on the recommendations, with income and goals, imports and the grand ETL added: one
tested engine, the kit's accounts, bus and PWA as they are, nothing private published.

**Revisit if.** the kit becomes public, the grand ETL prices every instrument held, or the engine's subprocess per
request proves too slow for the pages

## 2026-12-09 — pytest-cov as a dev dependency for the coverage report

**Context.** The brain's audit reads each project's coverage from the report its CI writes (projects.yaml
repos[].tools.coverage: pytest-cov, reports/coverage.xml).

**Decision.** pytest-cov joins the dev extra; CI runs pytest --cov=patrimoine with a floor of 80 % and writes
reports/coverage.xml. It is a dev dependency only: the package installs without it.

**Why.** The standard coverage plugin of pytest, maintained by the pytest-dev organisation; no runtime cost.

**Revisit if.** coverage moves to another runner

## 2026-12-10 — Patrimoine takes the hub kit by hub.ps1 new -Installed from a worktree, not by adopt; the kit's files installed and git-ignored

**Context.** PA-3 and PA-4 (2026-12-09): the hub kit's web template adopted into this public repo, its server calling
the Python engine, the kit's files installed from the kit's local checkout and git-ignored. hub.ps1 had two ways in:
adopt (an app the hub lists already, its kit.json in the folder) and new (an app not listed: the kit's files, the
hub's manifest, the machine entry). Neither kept the kit's files out of git, and new -Root on a worktree recorded the
worktree as the machine's root.

**Decision.** Patrimoine is born in the hub by hub.ps1 new patrimoine -Root <worktree> -Template web -Installed
-NoBrain -Category finance (hub-apps ADR-099, the hub-apps PR of the option): kit.json says files installed and is the
one kit file committed; the .gitignore block between '# >>> hub kit' and '# <<< hub kit', written by new and adopt,
names every other kit file; the machine entry names the main checkout. The app owns src/app.ts (its routes on the
kit's Hono server), src/server/ (the routes and the engine runner, no framework) and their tests. GitHub's CI runs the
engine's tests and tests/server on Node's own runner; the kit's lint, typecheck and Vitest run where the kit is laid
(hub.ps1 ci patrimoine, job kit-test). A clone gets the kit with hub.ps1 adopt patrimoine -Apply, then install.ps1
-Apply.

**Scope.** the app's server and how the kit is taken

**Why.** adopt needs the hub's manifest first and lays nothing out of git; new writes the manifest and, with
-Installed, the block, in one step from a worktree whose PR carries kit.json and .gitignore only. -NoBrain: the brain
exists (brain project new, 2026-12-09). A route module without Hono is what GitHub's CI can test with no kit file and
no dependency.

**Target compatibility.**
- `wi-patrimoine-pages`: extension-point (the pages take web/index.html and web/app.js as their own with git add -f;
  the next adopt names web/'s other kit files one by one)
- `wi-patrimoine-imports`: compatible (an import is a new verb or route of the same shape)

**Revisit if.** the kit becomes public; GitHub's runners can fetch the private kit; the pages need a file of the kit
as their own (then git add -f and adopt narrows the block)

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
- The owner answered PA-1 to PA-7 (asked in the owner's private brain, as this repo is public): the v1 spec
  spec-patrimoine-app-v1 and its ADR; twelve items for v1, two blocked on their other side (VCC's bus state, the grand
  ETL's prices).
- PA-5: LICENSE without « confidential »; PA-7: propose and optimize worded as gaps to the declared target, a test
  refuses advice words.
- The v1 engine built (RoJLD/patrimoine#3): data home outside the repo, dated snapshots with frozen prices and the
  history, the split by currency, loans with their schedule, income and goals, the JSON API the app's server will
  call; four versioned formats; 111 tests, coverage 98 %.
- brain audit --diff: api.run and capture split under the complexity bar, the seven older specs anchored as Spec
  nodes; the template's docs and the rendered hooks' tests deferred to wi-debt-patrimoine.

## 2026-12-10 — wi-patrimoine-brain closed

- wi-patrimoine-brain done (patrimoine #1): Patrimoine's own brain in its public repo; nothing personal in the tree
- wi-patrimoine-ci-reports done (patrimoine #1): CI writes reports/ruff.sarif, junit.xml, coverage.xml (floor 80 %),
  merged with the brain's birth
- wi-patrimoine-design done (patrimoine #2): Patrimoine v1 design (the owner's answers PA-1..PA-7); gaps, not advice;
  LICENSE wording
- wi-patrimoine-licence done (patrimoine #2): LICENSE: all rights reserved, « confidential » dropped (PA-5)
- wi-patrimoine-advice-boundary done (patrimoine #2): propose and optimize kept as computations, worded as gaps to the
  declared target (PA-7)
- wi-patrimoine-gap-wording done (patrimoine #2): direction au-dessus de la cible / sous la cible, « pas un conseil,
  aucun ordre », a test refuses advice words
- wi-patrimoine-data-home done (patrimoine #3): data optional: PATRIMOINE_DATA, else BRAIN_HOME app-data/patrimoine;
  atomic writes
- wi-patrimoine-history done (patrimoine #3): snapshots/<date>.yaml with frozen prices and FX; the history values each
  at its own prices
- wi-patrimoine-currency-allocation done (patrimoine #3): by_currency in the consolidated report; one price per
  instrument per consolidation
- wi-patrimoine-loans done (patrimoine #3): constant-payment schedule, principal left at a date, added as the
  snapshot's liability
- wi-patrimoine-income-goals done (patrimoine #3): income by month weighted by ownership; a goal's gap and the
  constant monthly amount or rate
- wi-patrimoine-api done (patrimoine #3): patrimoine api summary|history|allocation|loans|income|goals|snapshot-add;
  python -m patrimoine

## 2026-12-10 — The app's server and the hub kit, installed

- wi-patrimoine-kit-adopt done (patrimoine #5): the hub kit's web template adopted with hub.ps1 new -Installed, an
  option added to the hub by the hub's #154 (ADR-099: kit.json files installed, a .gitignore block naming every kit
  file, new from a worktree records the main checkout, the local CI lays the kit and runs kit-test; kit 0.28.3 fixes
  the web template's lint and coverage); the hub's manifest by the hub's #155 (port 8840).
- The server: GET /api/health and one route per engine verb (POST /api/snapshot-add), each running python -m
  patrimoine api once; nothing computed in Node. Tests on Node's own runner in GitHub CI (29, the real engine
  included) and on the kit's Vitest where the kit is laid (25); built and served end to end on invented data.
- brain check was red on master (17 anchors without a fragment, brain 0.10.0): fixed in #5.
- Waits on the owner (props.external_blocker on wi-patrimoine-pages): .\hub.ps1 adopt patrimoine -Apply in the hub's
  checkout, then .\install.ps1 -Apply here, then .\hub.ps1 launch patrimoine.
- wi-patrimoine-pages: the owner's install gestures done (kit adopted, install applied, launched by the hub; health ok
  on 8840); the pages can be built

## 2026-12-11 — The four pages and the public check, merged

- wi-patrimoine-public-guard done (patrimoine #8): brain check --public --history green (0 findings) with engine.pin
  v0.11.0 (the engine's own-ids fix); the owner's name, the kit repo's name and ADR ids out of the tree's own text;
  rules/global.md in this repo's own words; four append-only lines rewritten once with the owner's go; the changed
  lines inventoried outside the repo for the private brain
- wi-patrimoine-pages done (patrimoine #9): Bilan, Comptes, Immobilier, Revenus et objectifs on the hub kit's
  hubui.page over the API; engine verbs accounts, income-add, goal-set, loan-set, income-remove, goal-remove,
  loan-remove and snapshot-add's merge; static files served no-cache; two ADRs, two Feature nodes
- Verified: pytest 127, node --test 52, vitest 29, tsc, eslint, coverage 83 %, brain audit --diff clean, GitHub CI and
  hub-ci/local green on both heads; the app run on invented data in the browser
- Follow-ups: hub.ps1 ci -Pr assumes a main branch (lib/ci.ps1:315), run by -Ref here; the kit's data bound to the
  owner's declared storage (an idea sent to the coordinator)
- Applies on the owner's machine: pnpm build in the main checkout, then the app relaunched by the hub, for the new
  routes and the no-cache middleware

## 2026-12-23 — Wording: the ownership structures are models

- The ownership structures in this repo's specs, examples and fixtures are invented examples or modelling targets;
  none of them states that an entity exists. No change to the code or the specs.

## 2026-12-25 — Patrimoine without the hub

- wi-patrimoine-alone done: kit.json names the kit's commit, setup.mjs takes it out of git and makes .venv,
  tools/app.mjs opens, updates, links and unlinks
- Verified on Linux with invented data: a broken update put the code and the data home back; Windows not tried

## 2026-12-26 — The prices from the grand ETL, by a setting

- wi-patrimoine-etl-prices: collect.yaml, the feed read with the own sources behind it, the Comptes page's form;
  nothing writes the feed yet, tried on invented data
- The ETL's folder is now `etl`, its role, and the app calls the project by its new name, Aqueduc.
- Shares can be priced at Euronext's close, by ISIN and without a key (wi-patrimoine-euronext-closes): three public
  titles read for real on 2026-12-26, one compared with a public page. Stooq's address reset the connection from a
  cloud machine: its closure is reported by others, not proved here.

## 2026-12-26 — The articles behind the tax rates

- wi-patrimoine-legal-texts: fiscal_fr moved from Vision as patrimoine.legal; the reader now knows numbers such as 150
  VH bis and L. 136-6, which it cut short or missed
- The default rate on securities and digital assets goes from 30 % to 31.4 %, read on public pages on 2026-12-26 (loi
  n° 2025-1403), not in the consolidated codes: their site was not reachable from there

## 2026-12-26 — Files imported from a bank or a broker

- wi-patrimoine-imports: OFX and CSV read by the engine (import-read), reviewed on the Comptes page, merged by
  snapshot-add; one instrument held in two accounts now keeps one price
- Tried in a browser on Linux with invented files; no bank's real file tested, Windows not tried

## 2027-01-02 — DeFi positions, read from the protocols

- wi-patrimoine-defi-read: Aave v3 read through a public node, off by default, outside the balance sheet
- Tried on an invented node alone: no public node could be reached from the cloud machine, so no real address was read

## 2027-01-02 — The whole risk in one view

- wi-patrimoine-global-risk: exposure, shocks, volatility and limits, by the engine, a command and the tab Risque;
  built and tried on invented data alone
- Value at risk is left to the pricing library; a fund run on paper is never counted

## 2027-01-02 — The first real use: a PEA's tax, and the latent tax of what the pages entered

- wi-patrimoine-pea-tax: the plan is taxed as one, « Préciser un PEA » asks its opening day and payments, and the
  Bilan shows the latent tax; rates compared with public pages, no official text read for 2027.
- patrimoine tax reads the latest snapshot; the other commands still read group.yaml alone
  (wi-patrimoine-cli-snapshot).
- First start tried in a browser from an empty data home with invented data: owner, account, line, PEA, Bilan.

## 2027-01-02 — The reserve, the retirement and the tax return's list

- Fifth tab « Réserve, retraite, impôts », engine verbs personal and personal-set, file personal.yaml v1; tried in a
  browser on invented data
- Rules read on 2027-01-02: the Cnav's circular 2026-07 for the ages and quarters, the 2026 forms for the boxes; to
  read again when the 2027 forms are out
- Left: the gain of each crypto sale (form 2086), and the month's expenses taken from Budget instead of typed

## 2027-01-02 — The crypto-assets and the cash are told too

- wi-patrimoine-avoirs-feed: avoirs.json beside positions.json, read by Valeur contre cours; invented data only.

## 2027-01-02 — The budget's months beside the goals

- wi-patrimoine-budget-savings: budget/mois v1 is read, never copied nor added to income.yaml; invented data only.

## 2027-01-02 — Morpho's markets and vaults, read beside Aave

- wi-patrimoine-defi-protocols: off until protocols names it; the places from Morpho's API, the figures from the
  contracts
- The market arithmetic gives the same amounts as Morpho's npm package on 300 invented markets; no real address was
  read

## 2027-01-02 — The DeFi tab

- wi-patrimoine-defi-page: allow, name a wallet, read on a click; the tokens also held in an account are named,
  nothing enters the balance sheet
- Drawn in a browser with the kit's own renderer, desktop and phone widths, on invented answers

## 2027-01-02 — The exchanges with the other apps wait for a yes

- Positions, avoirs and the budget's months each need the owner's answer, asked on the page and kept by the kit
  (app-links.json); HUB_DATA serves for prices alone. Tried in a browser on invented data: nothing written before the
  yes, the file erased after the cut.
- The kit is the merged commit of its pull request 63 (0.114.0).

## 2027-01-02 — The gain of each crypto sale

- Form 2086's lines computed from the purchases and sales entered; the 2026 form and its notice's worked example are
  the reference. A sale's portfolio value is typed, no past price is guessed.
- The BOFiP and the code's text could not be read from here: the exempt sales' part is counted in the next sales, as
  the notice's wording suggests.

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
-NoBrain -Category finance (the hub's ADR-099, the hub's PR of the option): kit.json says files installed and is the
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

## 2026-12-10 — Patrimoine's pages: one hubui.page document over the API; the engine's write verbs and the account merge

**Context.** wi-patrimoine-pages (spec-patrimoine-app-v1 section 4): the four pages on the hub kit's UI. The spec's
API had one write (snapshot-add, a whole snapshot) and no read of the accounts; a form per account (PA-2) needs both,
and a usable app enters its loans, income and goals too.

**Decision.** The pages are one hubui.page/v1 document (web/pages.js) drawn by the kit's ui/page.js, with a runtime
that maps the panels' verbs to the API and reshapes its JSON (no figure computed in the browser); web/index.html,
web/app.js and web/pages.js are the app's own (git add -f). patrimoine api gains a read, accounts (never calls a price
source), and three writes, income-add (append), goal-set and loan-set (upsert by id), each checked against its format
v1 and written atomically. snapshot-add takes merge: true: the lines replace those of the same account and instrument
in the snapshot the date starts from (its own, else the latest before it, else the group priced now), quantity 0
removes, every other line keeps its frozen price, source and date. A failure prints one line on stderr and exits 2.

**Scope.** patrimoine api's verbs and snapshot-add's body, the app's routes, the pages' document

**Why.** A form per account must not re-price or drop the other accounts; the kit's declarative page draws tables,
charts, stats and forms with no fork of the kit; the engine stays the one place that computes and writes; the formats
are unchanged (no new field), only the verbs and the body grow.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import writes its reviewed lines with merge: true)
- `wi-patrimoine-vcc-source`: compatible (VCC's positions merged per account the same way)
- Leaves open: removing an income record (no id in format income v1); a goal or loan removal verb

**Revisit if.** an import or VCC's source needs another merge key than account and instrument; the kit's page gains a
runtime of its own; the engine per request proves too slow for four tabs

## 2026-12-10 — Patrimoine's removals: an income record named by its content, a goal or a loan by its id; the app's static files no-cache

**Context.** The pages entered income, goals and loans with no way to take one back; format income v1 has no id. The
kit's static server sends no Cache-Control, so a browser kept an old pages.js after an update.

**Decision.** income-remove removes the first record whose date, entity, kind, amount, currency and label are the
body's (the page sends the record income lists in records); goal-remove and loan-remove remove by id; each refuses
what it does not find and writes atomically like the other writes. The page asks the browser's confirmation before a
removal and is built again after every write. src/app.ts marks a GET answered without Cache-Control no-cache, around
the kit's static files, without forking the kit.

**Scope.** patrimoine api's removal verbs and their routes

**Why.** No format change (an id in income would be a v2 with its migration); naming a record by its content deletes
nothing else when the file changed meanwhile; no-cache revalidates a local file for nothing and never serves a stale
page.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an imported income record is removed the same way, by its content)

**Revisit if.** income records need an id (a v2 of the format); the kit's server sets its own cache policy

## 2026-12-26 — The prices come from Patrimoine's own sources or from the grand ETL's file, as a setting says

**Context.** The grand ETL is to collect market prices for several apps, Patrimoine among them. Its owner decided on
2026-12-26 that an app keeps its own collection and may hand it to the ETL by a setting, with an automatic return to
its own.

**Decision.** collect.yaml (format collect v1) says own, the default, or delegated. Delegated, the ETL's price comes
first in the source sweep and the mapped live sources stay behind it, asked for each instrument the ETL lacks; a
mapped instrument that nobody prices still fails loud. The ETL is read as a file of the common folder HUB_DATA names,
in the hub kit's feed format 1, never as a service. A price keeps the ETL's source name and the day it is of.
patrimoine api gains collect (a read) and collect-set (a write), and the app writes the public references of
sources.yaml for the ETL, nothing of the positions.

**Scope.** the format collect v1, the two verbs, the reading of the feed format 1 and the list of references

**Why.** The figures must not depend on another program: the fallback is the code that ran before. A price given with
its own day is honest over a weekend, where the day of asking would make it look fresh. The currency must match the
one mapped, letter for letter, since GBp is a hundredth of GBP.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import gives its own prices)
- `wi-patrimoine-vcc-source`: compatible (positions, not prices)
- Leaves open: the exchange rates, still fx.yaml; the bus topic etl/prix/titre, which may announce a file

**Revisit if.** the ETL writes a price more often than once a day, or an instrument needs two sources compared

## 2026-12-26 — A security may be priced at Euronext's close, read in its free trade files

**Context.** Stooq's keyless address, the only source of shares here, is reported closed since October 2026, and its
key asks for a CAPTCHA. European law has Euronext publish its trades free of charge, fifteen minutes late.

**Decision.** A security of sources.yaml may say venue: euronext, with the city and the ISIN as its symbol; without a
venue it stays Stooq's. The close is the last ordinary trade of a day that is over. Patrimoine reads the files by
itself, and asks Aqueduc for the same reference when collection is delegated. The closes are kept in the data home's
cache until another trading day is over.

**Scope.** the optional key venue of a security in sources.yaml and the cache file euronext v1; for the owner's own
use

**Why.** It is official, needs no key or account, and its terms put no restriction on use, only on distribution. A
page asks for prices each time it opens: without the kept closes it would fetch several megabytes each time.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import gives its own prices)
- Leaves open: Frankfurt, Zurich, Copenhagen and the United States; whether Stooq's venue is removed

**Revisit if.** Euronext changes its files or its terms, or refuses programs

## 2026-12-26 — The first account makes group.yaml

**Context.** Nothing could make group.yaml: an app installed for a new person failed on every request.

**Decision.** The engine's verb account-add adds an account to group.yaml. In a data folder where nothing was entered
yet, it makes the file, with the person named as its one entity. Entries found without their group.yaml stay an error.

**Scope.** the verb account-add of the engine's JSON API and its route; group.yaml keeps its form

**Why.** A new person starts from the page. A file lost or a wrong folder is never hidden under a new group.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import finds its accounts there)
- Leaves open: making a holding, an SCI and who owns what from the page; renaming or removing an account; a version
  for group.yaml

**Revisit if.** group.yaml takes a version, or the page makes other entities

## 2026-12-26 — The shares held are told to the other apps by a file in the common folder

**Context.** The backlog had Patrimoine read the positions of Valeur contre cours. The owner decided the other way on
2026-12-26: Valeur contre cours takes positions typed by hand only while Patrimoine is not there.

**Decision.** Patrimoine writes patrimoine/shared/personal/patrimoine/positions.json in HUB_DATA, in the kit's feed
format 1: the shares of the securities accounts, their quantity and unit cost, no account name. It writes at each
change, never a first empty list, and only for the owner's own data home.

**Scope.** the file positions.json v1, one writer (Patrimoine), read by Valeur contre cours

**Why.** One app owns what is held. A file needs no service running, and each app still works without the other.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import ends in a snapshot, which the file follows)
- Leaves open: cash, crypto and property; the part of a holding its owner has; a bus message

**Revisit if.** another app needs more than the shares, or the kit's feed format moves

## 2026-12-26 — The app carries Aqueduc's price readers and the ECB's rates come before fx.yaml

**Context.** Patrimoine had no crypto price at all, its own copy of the Euronext reader, and exchange rates typed by
hand that went stale unseen. The owner wants each app to work alone, on 2026-12-26.

**Decision.** Aqueduc's library is a dependency, pinned by its tag. It reads Binance, Euronext and the ECB from the
owner's computer, for personal use, and keeps its answers in the data home's cache. Aqueduc's file stays first when
collection is delegated. A rate is the ECB's; fx.yaml serves a currency it lacks, or while it does not answer. The
extra live is removed.

**Scope.** the dependency aqueduc, the rule between the ECB and fx.yaml, the optional field fx_from of a snapshot, the
end of the extra live

**Why.** One reader of each site for all the apps, corrected in one place. An official dated rate is better than an
undated one, and the page shows which one was used.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import gives its own prices)
- Leaves open: a key for Stooq; a way for the owner to have fx.yaml win; a paid or shared use, which Binance's and
  Euronext's terms do not allow

**Revisit if.** Patrimoine is given to a company or sold, or Aqueduc's stable functions change

## 2026-12-26 — A line without a price is left out and named, never hidden, never frozen

**Context.** One line without a price or a rate made every figure fail: the page showed no balance at all.

**Decision.** summary, allocation, goals, consolidate and allocate answer without that line, with complete false and
unpriced naming it and why; the page marks the totals incomplete. A snapshot, tax, risk and propose refuse, naming the
lines. The typed price of a mapped instrument is never used in place of its source.

**Scope.** the fields complete, unpriced and rates of the engine's JSON API

**Why.** A partial total said to be partial is useful today; kept in the history, it would look like a loss for good.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import's lines have their price)
- Leaves open: a snapshot that would keep lines without a price

**Revisit if.** a source stays silent so often that no snapshot can be taken

## 2026-12-26 — A refresh is a new snapshot of the day, and a silent source leaves the last price with its date

**Context.** The balance shows the latest snapshot at its frozen prices: no gesture brought it to today's prices,
short of typing each line again.

**Decision.** The verb snapshot-refresh writes today's snapshot from the latest one. Lines with a price source take
the price of now, the rates are today's, the typed prices stay. A silent source's line keeps its last price, source
and date, and is named in kept. Nothing is written when no source answers.

**Scope.** the verb snapshot-refresh of the engine's JSON API and its route

**Why.** The past never moves. One silent source must not block the others, and the date says how old its price is.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an import makes a snapshot, which a refresh starts from)
- Leaves open: a refresh by itself each day; choosing an instrument's price source from the page

**Revisit if.** refreshes are taken so often that the history needs thinning

## 2026-12-26 — The page writes sources.yaml, one instrument at a time

**Context.** Only a file written by hand said where a price is read, out of reach of most people.

**Decision.** The verb source-set sets or removes one instrument's source, for a line already entered. It checks the
code, writes that entry alone, asks its price once and shows it. The source is kept when it gives no price for now,
with the reason.

**Scope.** the verb source-set of the engine's JSON API and its route; sources.yaml keeps its form

**Why.** Seeing the price is the surest check of a code. A source silent for a moment must not make the owner start
again.

**Target compatibility.**
- `wi-patrimoine-imports`: compatible (an imported line gets its source the same way)
- Leaves open: finding a title by its name; a version for sources.yaml

**Revisit if.** another price source is added, or sources.yaml takes a version

## 2026-12-26 — A default tax rate names its articles, and a legal text is read from the user's own file

**Context.** The default rates of tax.py named no source, and the 30 % on securities and digital assets had been out
of date since the social security act for 2026 (18.6 % of social levies, 31.4 % in all). Vision held two readers of
tax texts, fiscal_fr, by the same author.

**Decision.** The two readers move into patrimoine.legal, rewritten without their network loading. Each default rate
of an individual or a company names the articles it rests on and the day they were last checked; tax and tax.json show
them for the rates used, and a rate of the owner's own claims none. The command legal-text reads one file the user
saved. No text ships with the app, and the day a version takes effect is never taken from a publication date.

**Scope.** the legal-text command (file, --number, --since, JSON on stdout) and the rates list added to tax.json;
indicative defaults for a French resident, one set of rates at a time

**Why.** A figure without its source cannot be checked, and a stale rate stays unseen. A file the user saved needs no
key, no scraping and no licence question.

**Target compatibility.**
- Leaves open: rates by year, reduced rates and holding-period reliefs, other countries

**Revisit if.** a source of the consolidated texts can be read under its terms without a key, or the rates have to
follow the year of each sale

## 2026-12-26 — An imported file is read by its own rules, reviewed line by line, and never kept

**Context.** Every line was typed by hand. Banks and brokers give OFX or CSV files, each bank its own columns, and no
real file may enter this public repo to test one.

**Decision.** The verb import-read takes a file and an account, and answers what would change; it writes nothing and
names no institution: OFX by its tags, CSV by its column titles. The owner corrects or unticks lines, and snapshot-add
merges the ticked ones. A title absent from the file stays unless ticked. A balance the file does not say is asked,
never added up. A snapshot's line may hold its isin, optional, which finds it at the next import.

**Scope.** the verb import-read of the engine's JSON API and its route; the optional field isin of a snapshot's line
(format snapshot v1, a patch)

**Why.** A wrong reading must be seen before it counts. A reader by bank would need real files, and break at each
change of theirs.

**Target compatibility.**
- Leaves open: Excel workbooks; naming a file's columns by hand; income read from the operations; rules of one bank's
  own

**Revisit if.** a bank's file is often misread, or its titles are not known

## 2026-12-29 — The kit comes from its public repo, still installed and never committed

**Context.** The ADR of 2026-12-10 rested on a private kit. The kit now has a public repo (app-kit, MIT), so
its condition to revisit is met.

**Decision.** kit.json names a commit of app-kit, and setup.mjs takes it from there without an address. The kit's
files stay installed and git-ignored; --kit names another copy.

**Scope.** where the kit is taken from; its files stay out of this repo

**Why.** Anyone can install the app now. Committing the kit's files would copy 100 files and more here, and each new
kit would be a large change to review.

**Target compatibility.**
- Leaves open: GitHub's CI running the tests bound to the kit

**Revisit if.** GitHub's CI needs the kit's files, or app-kit is published as a package

## 2027-01-02 — DeFi positions are read from the protocols themselves, off by default

**Context.** The owner wants to follow DeFi positions, for personal use and read only. An aggregator covers thousands
of protocols, but needs a key and sees every address. Until now Patrimoine sent out public price references alone.

**Decision.** Patrimoine reads each protocol's contracts through a public node, by public address, with eth_call
alone. defi.yaml holds the addresses, in the data home; reading is off until turned on, and asks only when defi-read
is called. The positions stay out of the balance sheet until a rule avoids counting them twice.

**Scope.** the format defi v1; the verbs defi, defi-set and defi-read; the cache cache/defi.json

**Why.** No account, no key and no single service that holds the list of the wallets. The price is one reader to write
per protocol.

**Target compatibility.**
- Leaves open: the protocol and chain of a balance sheet line; an aggregator as one more source; the account a wallet
  belongs to

**Revisit if.** the owner uses more protocols than can be kept up, or public nodes stop answering

## 2027-01-02 — The whole risk lives in Patrimoine, on declared shocks, and a paper fund is never counted

**Context.** Each tool had its own limits; none added up the shares, the cryptos and the money in a fund. This app's
brief already plans guardrails and stress tests.

**Decision.** Patrimoine shows it: a read verb and a command, exposure, and the tab Risque. It rests on declared
shocks, yearly volatilities and correlations (risk_model.yaml), with round default shocks marked as such. A pair without a
correlation has its risks added up, and a class a shock says nothing of is named. Real money paid into a fund is a line
of a new asset class, fund: illiquid, taxed by convention as a
security. A stablecoin has its own class, stablecoin, not shocked as a crypto. A debt is a fixed sum, unless it names the
asset class it moves with, as ETH borrowed. A fund run on paper is never read nor
counted.

**Scope.** the asset classes fund and stablecoin in group.yaml and the snapshots (an older version refuses them); the optional key
asset_class of a liability; the keys correlations
and scenarios of risk_model.yaml; the command and the verb exposure

**Why.** This app alone holds every asset, at prices already sourced and dated. Value at risk needs price histories
and belongs to a pricing library: writing it here too would make two of them, and this public repo cannot depend on a
private one.

**Target compatibility.**
- Leaves open: value at risk from a published library; the assumptions entered from the page; shocks on currencies and
  interest rates; a fund's value read from its own tool; the protocol a token is placed in and a collateral's forced sale

**Revisit if.** a fund holds real money and publishes its value, or the default shocks are taken for forecasts

## 2027-01-02 — A PEA is taxed as one plan, and its opening day and payments are kept on the account

**Context.** A person's PEA was taxed line by line at the ordinary rate, and nothing recorded when it was opened or
what was paid in.

**Decision.** An account may carry opened and contributions, both optional and a PEA's alone; the engine gains the
verbs tax and account-set; the plan's gain is its value, cash included, less the payments, at pea_after_5_years from
its fifth anniversary on and the ordinary rate before.

**Scope.** the fields opened and contributions, the rate pea_after_5_years, the verbs tax and account-set, up to
version 1

**Why.** The law taxes the plan, not the line; optional fields leave every file written before readable, and a missing
fact takes the higher rate and is said.

**Target compatibility.**
- Leaves open: the lower levies on gains made before 2018, the exempt early withdrawals, a PEA-PME sharing its ceiling

**Revisit if.** a finance law changes the rates or the five years

## 2027-01-02 — The reserve, the retirement and the tax return's list are kept in personal.yaml

**Context.** No app held the safety reserve, the retirement or the preparation of the tax return; the v1 design leaves
tax returns out.

**Decision.** The engine gains the verbs personal and personal-set and the file personal.yaml (format personal v1):
monthly_expenses_eur, reserve_months, birth_date, quarters and quarters_on, each optional. It lists what a return
needs; it files nothing, and the owner chooses the reserve's target.

**Scope.** the format personal v1, the verbs personal and personal-set, up to version 1

**Why.** The accounts and the income are already in this app; optional fields let the owner fill one subject without
the others, and a missing fact is said.

**Target compatibility.**
- Leaves open: the gain of each crypto sale, the month's expenses read from another app, employee savings, a pension's
  amount

**Revisit if.** the tax forms of a new year or a pension law changes what is listed

## 2027-01-02 — The crypto-assets and the cash are told in a second file, which names the parts it covers

**Context.** positions.json v1 says it holds shares alone, and its readers refuse any other kind of account.

**Decision.** avoirs.json v1, beside it, holds the crypto-assets and the cash of the CTO and PEA accounts, in euros at
the latest snapshot's frozen prices and rates; covers names the parts ever entered; a bank's balance is never told.

**Scope.** avoirs.json v1, its records and covers, up to version 1

**Why.** A second file leaves every reader of the first working; covers tells an app apart a part sold and a part
never entered.

**Target compatibility.**
- Leaves open: other assets, the payments, one wallet apart from another

**Revisit if.** a reader needs the wallets one by one

## 2027-01-02 — Morpho's places come from its API, its figures from the contracts

**Context.** Morpho's contracts do not list what an address holds, and hold no price in dollars. Its GraphQL API
closes on 2027-01-31; its REST API needs no key.

**Decision.** Morpho is read only when protocols names it, because its API then learns the addresses. The API says
which markets and vaults, and what a vault earned over seven days; every amount, debt and price is read from the
contracts. Aave's oracle prices the token lent, the market's own oracle the collateral. A token Aave does not list has
no value: it is said unknown, never zero.

**Scope.** the key protocols of defi.yaml v1; the keys market, rate_basis and protocol (of a fault) of the reading

**Why.** A debt and its distance to a liquidation are not taken from a third party when the chain says them. No new
price source.

**Target compatibility.**
- Leaves open: another source of prices for the tokens Aave does not list; other protocols

**Revisit if.** the API closes or asks for a key, or most positions have no price

## 2027-01-02 — Nothing goes between this app and another one without the owner's yes, one per exchange

**Context.** A common folder set for the computer was enough for positions.json, avoirs.json and the budget's months
to go from one app to another; the owner was never asked.

**Decision.** The three exchanges each need a yes, kept by the app kit in app-links.json beside the brain's folder;
the engine asks it before each write and each read, through links.py, the kit's file copied as it is. No answer, a
damaged file and a newer format are a no. The folder is the one that file names, no longer HUB_DATA. The collection of
prices keeps its own setting.

**Scope.** the exchanges budget/mois, patrimoine/positions and patrimoine/avoirs, app-links.json v1 as read by the
engine, up to version 1

**Why.** One file of answers for every app means one question per exchange, whichever app is opened first, and one
place to cut it; the kit holds the format, so no app invents its own.

**Target compatibility.**
- Leaves open: other exchanges and other readers, each with its own question; a lock between the apps, which this is
  not

**Revisit if.** an app on another computer or another account needs an exchange

## 2027-01-02 — The gain of each crypto sale is computed by the lines of form 2086, from purchases and sales the owner enters

**Context.** The tax return's list named form 2086 and left its computation out: the gain of a sale depends on every
purchase and sale before it.

**Decision.** The engine gains the verbs crypto-sales, crypto-add and crypto-remove and the file crypto_sales.yaml
(format crypto-sales v1): operations, each a purchase (what was paid) or a sale (its price, its fees, what the whole
portfolio was worth just before). The gains are computed at each read and never stored. The sale's portfolio value is
typed: no past price is guessed.

**Scope.** the format crypto-sales v1, the three verbs, sales from 2019 on, up to version 1

**Why.** The law counts the whole portfolio, not the coin sold, so a file of operations is enough and a removal
corrects every later sale.

**Target compatibility.**
- Leaves open: an exchange with a cash adjustment, cryptos received as a gift or earned, the household's other sales,
  the import of a platform's file

**Revisit if.** a finance law or a new form 2086 changes the lines or the 305 euros

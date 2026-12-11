# The owner's rules for every project

Injected by the brain into each agent session of its projects (config.json `rules`). A project adds its own in its
`CLAUDE.md` or `AGENTS.md`, and where the two disagree, the project's rule applies. The owner edits this file freely.

## When an item counts as finished

Its change comes with its documentation: README, docs and CHANGELOG move in the same change as the behaviour, the
commands or the configuration they describe. A test covers the new behaviour wherever a test can be written. The
graph links the item to its spec, its ADR and the code it touches. The change is merged, the item is closed with its
PR and its date, and the project's journal says so. Then its session is archived (the close-item procedure, step 5):
a session archives itself once it has merged its own PR and finished what follows the merge, and a coordinator
archives a child whose report says merged and verified; neither ever archives a session still running or one holding
uncommitted or unmerged work.

## Backlog and journal

- Keep the backlog (the work layer of `notes/graph`) current while working; `brain item close` records what was
  finished, with its PR and date. An idea or a follow-up goes into the backlog on the day it comes up, not only into
  a conversation.
- Write one dated journal entry per working day with `brain journal add`.
- Kanban, roadmap and decision queue are produced by `brain refresh`; nobody edits them by hand.

## Decisions

- What the owner decides is written once, with `brain adr new`, in the decision log, which only grows.
- A choice left to the owner is asked with `brain decision ask`: a few options, what each one changes, and the one
  recommended first, with why. It waits in the decision queue until answered, then is applied and acknowledged
  (`brain decision ack`).

## A script before a rule

A new rule is written only for what takes judgement: first see whether a script, a checking hook or an existing
command already covers it.

## Secrets and data

No agent ever types a secret; keys are the owner's to add. Each data source's terms are respected.

## Never

What no session does (`brain brief` repeats this list in each sub-session's brief):

- type a secret;
- tag a release, create a repository, a scheduled task or a service, or act on money, keys or accounts: those are the
  owner's calls;
- record an answer of the owner's that another session relayed: the session that asked records it.

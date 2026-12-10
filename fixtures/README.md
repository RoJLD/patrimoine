# Fixtures

The data the tests of this repo run on: an invented owner, invented people, hosts and projects, never a real name,
machine, path, address or key. The files here are on the engine side of `boundary.yaml`: they may be published one
day as they are, and `brain check` refuses a private term, a secret, an e-mail address or a home folder in them from
the first commit.

In Patrimoine: the versioned formats of `spec-patrimoine-app-v1` §6 (`wi-patrimoine-history`, `wi-patrimoine-loans`, `wi-patrimoine-income-goals`) keep their older files under `formats/` (since #3); the engine's invented group and prices are `tests/fixtures/`, which the app server's tests copy into a temporary data folder (`tests/server/engine.spec.ts`, `tests/app.test.ts`).

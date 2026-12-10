# Formats and versions

Every file this project writes and reads back (a configuration, a state file, a cache, an export, a message) is a
format, listed below with its version. The rule is tolerant readers, strict writers:

- a reader keeps what it does not know (a note, the file kept as written) and reads an older version as it was
  written;
- a writer writes only what it knows, and a version field (`v`) says which;
- a file of a higher version than the reader knows is refused, never overwritten;
- a format that moves (a field removed, a type narrowed, a new required field) is a minor version, with its migration
  and the fixtures of its older version, `fixtures/formats/<format>/v<N>/older.*`, which the tests read
  (`tests/conftest.py`, `old_formats`); an optional field added is a patch.

| Format | Where | Version | Unknown field or key (read mode) | Higher `v` |
|---|---|---|---|---|
| snapshot | `<data>/snapshots/<date>.yaml` | `v: 1` (`patrimoine.snapshots.Snapshot`) | kept on read (`extra=allow`) | refused (`FormatTooNew`), never overwritten |
| loans | `<data>/loans.yaml` | `v: 1` (`patrimoine.loans.Loan`) | kept on read | refused |
| income | `<data>/income.yaml` | `v: 1` (`patrimoine.income.IncomeRecord`) | kept on read | refused |
| goals | `<data>/goals.yaml` | `v: 1` (`patrimoine.income.Goal`) | kept on read | refused |

The snapshots, their history and the loans are `wi-patrimoine-history` and `wi-patrimoine-loans`; income and goals
`wi-patrimoine-income-goals` (`spec-patrimoine-app-v1` §6), all four merged in #3. `<data>` is the data home (`patrimoine.datahome`): `--data`, else `PATRIMOINE_DATA`, else
`<BRAIN_HOME>/app-data/patrimoine`, outside the repo. The older inputs (`group.yaml`, `prices.yaml`, `fx.yaml`,
`sources.yaml`, `target.yaml`, `limits.yaml`, `risk_model.yaml`, `tax_rules.yaml`) carry no version yet: they are
read as they are, and the CLI writes `report.json` and the other `*.json` outputs into the data folder. The app's
server writes none of these files itself: its `POST /api/snapshot-add` passes the body to the engine's `snapshot-add`,
which writes the snapshot (`wi-patrimoine-kit-adopt`, #5).

# Exadata PL/SQL + Informatica → Databricks migration demo

A realistic, **day-zero** Oracle estate for a fictional commercial-vehicle maker (KCV Vehicles): the nightly
manufacturing and warranty close on Exadata (PL/SQL packages, a row trigger, a materialized view, `DBMS_SCHEDULER`)
fed by Informatica PowerCenter 10.5. Plus an offline harness and a Migration Workbench UI. Devin performs the migration
live: **Assess → Rationalize → Convert → Reconcile**. All data is synthetic; no Oracle, Informatica or Databricks
credentials are needed.

![Flow](docs/flowchart.png)

## What is in the box

| Path | What it is |
| --- | --- |
| `oracle/` | DDL (18 tables, sequences, an object type), 7 PL/SQL packages (429 lines), a `FOR EACH ROW` trigger, a view, a materialized view, 3 scheduler jobs exported from `DBA_SCHEDULER_JOBS` |
| `informatica/` | PowerCenter repository export: 2 mappings (MES confirmations, dealer claims with a Router/reject path), workflow `wf_KCV_DAILY_LOAD`, parameter file |
| `legacy_ops/` | 90 days of `DBA_SCHEDULER_JOB_RUN_DETAILS`, `REP_SESS_LOG` and downstream consumers (ORDS API, OBIEE report, ad-hoc SQL) |
| `exadata_snapshot/`, `landing/` | Cut-over snapshot (after the 2026-11-29 close) and the two 2026-11-30 landing files (dealer CSV in German locale, MES feed in UTC) |
| `golden/` | What Oracle wrote when the real 2026-11-30 close ran on Oracle Database 23ai Free — the parity baseline |
| `databricks/` | Asset Bundle with a bronze landing pipeline; **empty** `pipelines/transformations/`; `migration_map.yml` (Oracle output → gold table, keys, tolerances) |
| `migration/` | Harness: estate parser + inventory, local Lakeflow run (`spark-pipelines`), row-level reconciliation, Workbench API |
| `workbench/` | React UI: overview, inventory, lineage, nightly close, decisions, conversion, reconciliation |
| `.agents/skills/` | Runbook Devin follows; conversion rules in `docs/CONVERSION_GUIDE.md` |

## Run it

Requires Python 3.11+, Java 17, Node 20+.

```bash
make setup     # .venv, npm deps, Chromium
make migrate   # pipeline + reconciliation + publish UI data (day zero: all 7 outputs PENDING)
make serve     # http://127.0.0.1:8766
make check     # ruff, tsc, pytest, Playwright
```

`make reset-demo` puts the Databricks target back to day zero after a rehearsal. Regenerating the golden outputs
needs Docker and is optional: see [docs/ORACLE_GOLDEN.md](docs/ORACLE_GOLDEN.md).

## Traps a naive conversion falls into

- `ADD_MONTHS` keeps month-end on month-end (2024-04-30 + 1 = 2024-05-31); Spark `add_months` returns 2024-05-30.
- The production day starts at 06:00 (`- 6/24`), so the 22:00–05:59 C shift belongs to the day it started.
- FX is "last rate on or before the claim date" via `KEEP (DENSE_RANK LAST …)` — an as-of join, not an equi-join.
- The dealer file is semicolon-delimited, `DD.MM.YYYY`, decimal comma, with a `TRL;<count>;<date>` trailer.
- Rejects follow Router group order: `BAD_DATE` > `FAILURE_AFTER_CLAIM` > `NEGATIVE_COST` > `UNKNOWN_VIN`.
- A `BEFORE INSERT OR UPDATE … FOR EACH ROW` trigger normalises VIN and derives `in_warranty`; Oracle `''` is `NULL`.
- The BOM explosion is recursive PL/SQL with effectivity (`EFF_TO` exclusive), phantoms and a depth guard.
- The 06:30 scheduler job only *assumes* the 05:30 PowerCenter workflow finished; nothing enforces it.
- `KCV_DEALER_STATEMENTS`, `PKG_DEALER_EXTRACT` and the staging table have no live consumers — retire, don't migrate.

Scenario, what is modelled vs. real, and research sources: [docs/SCENARIO.md](docs/SCENARIO.md).
Presenter script: [DEMO_NOTES.md](DEMO_NOTES.md).

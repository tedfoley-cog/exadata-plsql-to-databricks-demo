# Conversion guide — Exadata PL/SQL + PowerCenter → Lakeflow

Contents: 1. Targets · 2. PL/SQL · 3. PowerCenter · 4. Scheduler · 5. Reconciliation rules

## 1. Targets
- One file per business area in `databricks/pipelines/transformations/NN_<area>.sql`, Lakeflow SQL
  (`CREATE MATERIALIZED VIEW silver_… / gold_…`) reading only `bronze_*` tables from `pipelines/landing/`.
- Gold names, keys and tolerances come from `databricks/migration_map.yml`. Never change keys or tolerances.
- The run date is `2026-11-30` (`KCV_RUN_DATE`); express it once (e.g. a one-row `silver_run_context`) instead of
  `current_date()`.

## 2. PL/SQL

| Oracle | Lakeflow SQL |
| --- | --- |
| `MERGE INTO t USING s` | gold MV = snapshot rows anti-joined to new keys `UNION ALL` new/updated rows |
| `INSERT … SELECT` after `DELETE WHERE period = …` | the MV for that period; earlier periods from the snapshot |
| `ADD_MONTHS(d, n)` | Oracle keeps month-end on month-end: if `d = last_day(d)` use `last_day(add_months(d, n))` |
| `DATE ± n/24` | timestamp arithmetic in hours; check which day a boundary row belongs to |
| `MAX(x) KEEP (DENSE_RANK LAST ORDER BY d)` | as-of join + `max_by` / `ROW_NUMBER()` with the same order and tie-breaks |
| `NVL`, `DECODE`, `''` | `coalesce`, `CASE`; Oracle `''` is `NULL` — normalise with `nullif(trim(x), '')` |
| `ROUND(x, n)` on `NUMBER` | cast to `DECIMAL` before rounding; doubles round differently |
| recursive procedure | `WITH RECURSIVE` (Spark 4) with the same depth guard and effectivity predicates |
| `BULK COLLECT` / `FORALL` / collections | set-based SQL |
| `RAISE_APPLICATION_ERROR` | pipeline expectation (`CONSTRAINT … EXPECT … ON VIOLATION FAIL UPDATE`) |
| `PRAGMA AUTONOMOUS_TRANSACTION` logging | drop: pipeline event log replaces `ETL_RUN_LOG` |
| `FOR EACH ROW` trigger | fold the trigger body into the silver transformation that writes the table |
| materialized view | gold MV; `MEDIAN` → `percentile_cont(0.5)` cast to `DECIMAL` |

## 3. PowerCenter (`informatica/*.xml`)
- Source qualifier: read the landing file via the bronze table; check `$$` parameters in the `.par` file.
- Expression transformations: `TO_DATE(x, 'DD.MM.YYYY')`, `TO_DECIMAL(REPLACE(…))` — decimal comma, thousand dots.
- Router groups are evaluated in order; a row goes to the first matching reject group only. `DEFAULT1` is the clean path.
- Lookup with "Use Any Value" on duplicates: make the choice deterministic and document it.
- Trailer (`TRL;<count>;<date>`) rows are filtered out but their count is checked (expectation).
- Fixed UTC offsets from the parameter file stay fixed offsets.

## 4. Scheduler
`DBMS_SCHEDULER` jobs and the PowerCenter workflow become one Databricks job (`databricks/jobs/`). Do not convert
retired jobs.

## 5. Reconciliation rules
Never edit `golden/`, `exadata_snapshot/` or `landing/`; never widen tolerances; never special-case keys. A FAIL means
the conversion differs from Oracle — find the semantic difference.

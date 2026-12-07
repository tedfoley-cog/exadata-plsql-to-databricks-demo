---
name: migrate-exadata-to-databricks
description: Runbook for migrating the KCV Vehicles Exadata PL/SQL + Informatica PowerCenter nightly close in this repo to a Databricks Lakeflow declarative pipeline and proving row-level parity with Oracle offline. Use when asked to assess, convert, reconcile or demo the Oracle migration, or to drive the Migration Workbench.
---

# Migrate Exadata PL/SQL + PowerCenter → Databricks (this repo)

Everything runs offline. No Oracle, Informatica or Databricks credentials exist or are needed.

## 0. Environment
```bash
make setup            # once: .venv + workbench deps + Chromium
make serve            # Workbench + API on http://127.0.0.1:8766 (keep running in its own shell)
```
Drive the Workbench in the browser for every stage below; the buttons call the same harness as the CLI.

## 1. Assess (Overview, Inventory, Lineage, Nightly close)
- `python -m migration inventory` (or open Overview). Read `reports/inventory.json` → `reviewQueue`, `closeChain`.
- Read every package body in `oracle/packages/`, the trigger, the MV, both mappings and the `.par` file.

## 2. Rationalize (Decisions)
- Record a decision for every review-queue item (owner `@kcv.example`, target date ≥ 2026-11-30, ≥ 20-char
  justification, tick "reviewed flags"). Do not convert `RETIRE` assets.

## 3. Convert
Follow [docs/CONVERSION_GUIDE.md](../../../docs/CONVERSION_GUIDE.md). Write
`databricks/pipelines/transformations/NN_<area>.sql`, one gold MV per `migration_map.yml` output, reading `bronze_*`.
Delete `_placeholder.sql`. Optionally add the Databricks job to `databricks/jobs/`.

## 4. Reconcile
- Click **Run pipeline + reconcile** on the Reconciliation page (or `python -m migration all`).
- For every FAIL open the sample, find the Oracle/PowerCenter semantics the SQL missed, fix it, rerun.
  Never edit `golden/`, `exadata_snapshot/`, `landing/`; never widen tolerances; never special-case keys.
- Done = 7/7 outputs PASS. Then `EXPECT_PARITY=1 make test-ui`.

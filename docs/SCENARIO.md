# Scenario and provenance

**KCV Vehicles** (fictional) builds trucks and vans in two plants (Manisa `MNS`, Bursa `BRS`). Since 2014 the
manufacturing and warranty close has run on Exadata X9M in schema `KCV`:

1. 05:30 — PowerCenter workflow `wf_KCV_DAILY_LOAD` checks the dealer-portal trailer, then loads MES production
   confirmations (UTC) and dealer warranty claims (German-locale CSV) into staging, routing bad rows to `CLAIM_REJECTS`.
2. 06:30 — `DBMS_SCHEDULER` job `KCV_DAILY_CLOSE` runs `pkg_daily_close.run`: MES confirmations, warranty merge (through a
   row trigger), shift KPIs, warranty accrual, MRP explosion, MV refresh.
3. Consumers: the dealer-portal claim-status API (ORDS), an OBIEE Quality Council report and ad-hoc SQL users.

The migration target is a single Lakeflow declarative pipeline that starts from the cut-over snapshot (after the
2026-11-29 close) and must reproduce, row for row, what Oracle wrote when it ran the 2026-11-30 close.

## Real vs. modelled

| Item | Status |
| --- | --- |
| PL/SQL, DDL, trigger, MV, scheduler job syntax | Real Oracle: compiled and executed on Oracle Database 23ai Free |
| Golden outputs | Real Oracle output (`make golden`) |
| PowerCenter XML | Follows the `powrmart.dtd` repository-export structure (FOLDER / SOURCE / TARGET / MAPPING / TRANSFORMATION / CONNECTOR / WORKFLOW / SESSION); not imported into a live PowerCenter |
| PowerCenter execution | Emulated by `tools/informatica_emulator.py`, which mirrors the mapping expressions |
| Run history, consumers | Synthetic, shaped like `DBA_SCHEDULER_JOB_RUN_DETAILS` and `REP_SESS_LOG` |
| Plants, parts, dealers, VINs, people | Synthetic (seed `20261130`) |
| Databricks | OSS Spark 4.1 Declarative Pipelines run locally; the same SQL runs as a Databricks Lakeflow pipeline |

# Presenter notes — Exadata PL/SQL + Informatica → Databricks

Runtime: one live Devin session with this repo. Devin runs every step and drives the Workbench in its browser;
the presenter only talks and shares Devin's screen. ~20 minutes.

## Before the meeting
- Start from a clean checkout (day zero). In the session: `make setup && make migrate && make serve`.
- Open the Workbench (Overview) in Devin's browser.

## Scene 1 — Assess (4 min)
Prompt: *"Assess this Exadata schema and the PowerCenter repository. What runs every night and what can we drop?"*
- Overview: 7 packages, 429 PL/SQL lines, 3 scheduler jobs, 2 mappings; 13 items in the human-review queue.
- Inventory: open **pkg_mrp** — the `RECURSION` flag jumps to `explode_node` calling itself.
- Nightly close: the 05:30 workflow and the 06:30 job are coupled only by the clock. Point at the 2026-10-30 failure
  (`ORA-20010`, TCMB FX feed late) and the two trailer mismatches.
- Lineage: focus **WARRANTY_CLAIMS** → impact reaches the ORDS dealer-portal API and the OBIEE Quality Council report.

Talking point: run history and consumers drive dispositions — the dealer-statement job has failed since the SFTP
decommission and has no readers, so it retires with its package and staging table.

## Scene 2 — Rationalize (3 min)
Prompt: *"Record decisions for the review queue."*
- Devin records CONVERT for **pkg_mrp** with owner, date and justification; show the validation (non-company email,
  date before the cut-over, unticked "reviewed flags").

## Scene 3 — Convert (6 min)
Prompt: *"Convert the nightly close and both PowerCenter mappings to a Lakeflow declarative pipeline."*
- Devin writes `databricks/pipelines/transformations/*.sql` following `.agents/skills/`.
- Conversion page: pick **pkg_warranty**; PL/SQL on the left, Lakeflow SQL on the right. Landing files view shows the
  raw German-locale dealer file with its trailer.

## Scene 4 — Reconcile (6 min)
Prompt: *"Prove it matches what Oracle produced on 2026-11-30."*
- Devin clicks **Run pipeline + reconcile**. A typical first pass FAILs on one or more semantics (month-end
  `ADD_MONTHS`, the 06:00 production day, FX as-of, reject precedence).
- Open the mismatch sample; Devin explains the Oracle behaviour, fixes the SQL, reruns → 7/7 outputs PASS, row for row.

## Scene 5 — Wrap (1 min)
Devin opens a PR with the converted pipeline and the reconciliation report.

## Questions to expect
- *"Did Oracle really produce these numbers?"* — Yes: `make golden` loads the DDL and packages into Oracle Database
  23ai Free and runs `pkg_daily_close.run(DATE '2026-11-30')`. PowerCenter is emulated from the mapping XML (see
  docs/SCENARIO.md).
- *"What about the scheduler?"* — The close becomes a Databricks job: PowerCenter tasks and PL/SQL steps run as one
  pipeline update, so the 05:30/06:30 clock coupling disappears.
- *"What about the trigger?"* — Its logic moves into the silver transformation; there are no row triggers in Delta.

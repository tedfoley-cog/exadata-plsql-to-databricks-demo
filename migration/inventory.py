"""Assess: constructs, risk flags, proposed dispositions, lineage and run history for every legacy asset."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from .estate import Asset, Estate, strip_sql_comments

# (flag, regex, severity, note). severity: info = converts mechanically, review = needs a human eye, high = no direct equivalent.
SQL_RULES: list[tuple[str, str, str, str]] = [
    ("MERGE", r"\bMERGE\s+INTO\b", "info", "Upsert. Becomes dedupe + anti-join/union over the cutover snapshot (or AUTO CDC)."),
    ("KEEP_DENSE_RANK", r"KEEP\s*\(\s*DENSE_RANK", "review",
     "MAX(..) KEEP (DENSE_RANK FIRST|LAST ORDER BY ..): the tie-break order must be ported exactly (max_by / ROW_NUMBER)."),
    ("ADD_MONTHS_EOM", r"\bADD_MONTHS\s*\(", "review",
     "Oracle ADD_MONTHS keeps month-end dates on month-end (2024-04-30 + 1 = 2024-05-31); Spark add_months returns 2024-05-30. "
     "94 vehicles were built on a month-end, so warranty-expiry logic must use the Oracle rule."),
    ("SHIFT_DAY_ARITH", r"[-+]\s*c_day_start_hours\s*/\s*24", "review",
     "DATE ± n/24 arithmetic: production day starts 06:00 and C shift (22:00-05:59) belongs to the day it started."),
    ("RE_CLOSE_WINDOW", r"build_shift_kpi\s*\(\s*p_run_date\s*-\s*2", "review",
     "Only the last two production days are re-closed each night; older KPI rows are frozen even if late confirmations arrive."),
    ("PERIOD_SNAPSHOT", r"DELETE\s+FROM\s+warranty_accrual\s+WHERE\s+period_month\s*=", "review",
     "Accrual is a per-period snapshot: closed months are never recomputed, even when claim statuses change later."),
    ("RECURSION", r"$^", "high", "Recursive PL/SQL (explode_node calls itself). Becomes an iterative or recursive-CTE BOM explosion; keep "
     "the depth guard, effectivity (EFF_TO exclusive), phantom blow-through and compounding scrap."),
    ("ROW_TRIGGER", r"FOR\s+EACH\s+ROW", "high",
     "Row trigger side effects (dealer-code normalisation, blank -> selling dealer back-fill) are invisible to callers; fold them into the pipeline."),
    ("EMPTY_STRING_IS_NULL", r":new\.\w+\s+IS\s+NULL", "review", "Oracle stores '' as NULL. In Spark '' and NULL differ: blank dealer codes must be nulled first."),
    ("LAST_RATE_ON_OR_BEFORE", r"KEEP\s*\(\s*DENSE_RANK\s+LAST\s+ORDER\s+BY\s+rate_date", "review",
     "FX is published on business days only: weekend/holiday claims use the last rate on or before the claim date (as-of join)."),
    ("AUTONOMOUS_TX", r"PRAGMA\s+AUTONOMOUS_TRANSACTION", "review", "Log rows survive rollback. Replaced by the pipeline event log and job run history."),
    ("UTL_FILE", r"\bUTL_FILE\.", "high", "Writes OS files from inside the database; target mount was removed with the SFTP decommission."),
    ("RAISE_APPLICATION_ERROR", r"RAISE_APPLICATION_ERROR", "review", "Business assertion. Becomes a pipeline expectation that fails the update."),
    ("WHEN_OTHERS_ROLLBACK", r"WHEN\s+OTHERS\s+THEN\s+ROLLBACK", "review", "Catch-all rollback + re-raise. A pipeline update is atomic per table; alerting moves to the job."),
    ("SYSDATE_DEFAULT", r"\bSYSDATE\b", "review", "Run date defaults to SYSDATE in the DB time zone; make it an explicit pipeline parameter."),
    ("RESULT_CACHE", r"\bRESULT_CACHE\b", "info", "Function result cache; unnecessary once the lookup is a join."),
    ("BULK_COLLECT", r"BULK\s+COLLECT", "info", "Row-by-row collection processing; rewrite set-based."),
    ("COLLECTION_TABLE", r"\bTABLE\s*\(\s*l_\w+\s*\)", "info", "SQL over a PL/SQL nested-table collection (t_bom_node_tab)."),
    ("NOCOPY", r"\bNOCOPY\b", "info", "Pass-by-reference hint; no equivalent needed."),
    ("MEDIAN", r"\bMEDIAN\s*\(", "review",
     "MEDIAN/AVG over Oracle NUMBER is exact decimal. Spark median/percentile_cont return DOUBLE, so ROUND(x.x5, 1) can land one "
     "step lower; keep inputs DECIMAL and cast the median to DECIMAL before rounding."),
    ("MONTHS_BETWEEN", r"\bMONTHS_BETWEEN\s*\(", "info", "Spark months_between follows Oracle's 31-day rule."),
    ("TRUNC_DATE", r"\bTRUNC\s*\([^()]*,\s*'(?:IW|MM)'\s*\)", "info", "TRUNC(d,'IW'|'MM') -> date_trunc('WEEK'|'MONTH', d)."),
    ("DBMS_MVIEW", r"DBMS_MVIEW\.REFRESH", "info", "Complete MV refresh becomes a materialized view in the same pipeline."),
    ("SEQUENCE_KEY", r"\.NEXTVAL\b", "info", "Surrogate key from a sequence; use an identity column or drop it (natural key is claim_ref)."),
    ("DBMS_SCHEDULER", r"DBMS_SCHEDULER\.CREATE_JOB", "info", "Scheduler job becomes a Lakeflow Job."),
]

INFA_RULES: list[tuple[str, str, str, str]] = [
    ("FIXED_UTC_OFFSET", r"\$\$PLANT_UTC_OFFSET_HRS", "review",
     "UTC -> plant time adds a fixed +3h from the parameter file. Right for Türkiye since 2016; use from_utc_timestamp(ts, plants.timezone)."),
    ("LOCALE_PARSE", r"DD\.MM\.YYYY|REPLACESTR", "review",
     "Dealer file is ';'-delimited with DD.MM.YYYY dates and decimal commas ('14.013,16'). Invalid dates (31.11.2026) must be rejected: "
     "use try_to_date / try_cast, ANSI mode raises."),
    ("REJECT_PRECEDENCE", r"DECODE\(TRUE", "review", "Reject reason precedence: BAD_DATE > FAILURE_AFTER_CLAIM > NEGATIVE_COST > UNKNOWN_VIN."),
    ("TRAILER_RECORD", r"'TRL'", "info", "Trailer row TRL;<count>;<date> is filtered out; its count is checked by a shell task."),
    ("LOOKUP_ANY_VALUE", r"Use Any Value", "review", "Lookup returns any row on duplicate VINs; confirm VEHICLES.VIN is unique (it is the PK)."),
    ("SHELL_COMMAND_TASK", r'TYPE="Command"', "review", "Shell Command task gates the session; becomes an expectation on the bronze row count."),
    ("SESSSTARTTIME", r"SESSSTARTTIME", "info", "Load timestamp from the session start."),
]

TARGETS: dict[str, str] = {
    "package:PKG_MES": "gold_prod_confirmations, gold_plant_shift_kpi",
    "package:PKG_WARRANTY": "gold_warranty_claims, gold_warranty_accrual",
    "package:PKG_FX": "as-of join on bronze_kcv_fx_rates (inside gold_warranty_claims)",
    "package:PKG_MRP": "gold_material_requirements",
    "package:PKG_DAILY_CLOSE": "Lakeflow pipeline DAG + job kcv_daily_close",
    "package:PKG_ETL_LOG": "pipeline event log / system.lakeflow tables",
    "trigger:TRG_WARRANTY_CLAIMS_BIU": "silver_dlr_claims (normalise + back-fill)",
    "view:V_WARRANTY_CLAIM_DETAIL": "silver_warranty_claim_detail",
    "mview:MV_MODEL_QUALITY": "gold_mv_model_quality",
    "mapping:m_MES_CONF_STG": "silver_mes_conf",
    "mapping:m_DLR_CLAIMS_STG": "silver_dlr_claims, gold_claim_rejects",
    "workflow:wf_KCV_DAILY_LOAD": "Auto Loader file-arrival trigger on the landing volume",
    "job:KCV_DAILY_CLOSE": "Lakeflow Job kcv_daily_close",
    "paramfile:wf_KCV_DAILY_LOAD": "pipeline configuration (kcv.run_date, landing path)",
}


def _flags(a: Asset) -> list[dict[str, Any]]:
    text = a.source if a.kind in ("mapping", "workflow", "paramfile") else strip_sql_comments(a.source)
    rules = INFA_RULES if a.kind in ("mapping", "workflow", "paramfile") else SQL_RULES
    out: dict[str, dict[str, Any]] = {}
    for flag, pattern, sev, note in rules:
        for m in re.finditer(pattern, text, re.I):
            line = text[: m.start()].count("\n") + 1
            out.setdefault(flag, {"flag": flag, "severity": sev, "note": note, "lines": []})["lines"].append(line)
    for sp in a.meta.get("subprograms", []):
        if sp["recursive"]:
            rule = next(r for r in SQL_RULES if r[0] == "RECURSION")
            out["RECURSION"] = {"flag": "RECURSION", "severity": rule[2], "note": rule[3], "lines": [sp["line"]]}
    if a.kind == "workflow" and any(t["type"] == "Command" for t in a.meta.get("tasks", [])):
        out.setdefault("SHELL_COMMAND_TASK", {"flag": "SHELL_COMMAND_TASK", "severity": "review", "note": INFA_RULES[5][3], "lines": []})
    if a.kind == "paramfile":
        out.setdefault("FIXED_UTC_OFFSET", {"flag": "FIXED_UTC_OFFSET", "severity": "review", "note": INFA_RULES[0][3], "lines": []})
    return sorted(out.values(), key=lambda f: ({"high": 0, "review": 1, "info": 2}[f["severity"]], f["flag"]))


def _runs(a: Asset, estate: Estate) -> dict[str, Any] | None:
    if a.kind == "job":
        rows = [r for r in estate.ops["dba_scheduler_job_run_details"] if r["JOB_NAME"] == a.id]
    elif a.kind in ("workflow", "mapping"):
        names = {a.id} if a.kind == "workflow" else {f"s_{a.id}"}
        rows = [r for r in estate.ops["infa_rep_sess_log"] if (r["WORKFLOW_NAME"] in names or r["TASK_NAME"] in names)]
    else:
        return None
    if not rows:
        return {"runs90d": 0, "failed90d": 0, "lastRun": None, "lastStatus": None, "lastInfo": None}
    status_key = "STATUS" if a.kind == "job" else "RUN_STATUS"
    date_key = "LOG_DATE" if a.kind == "job" else "START_TIME"
    last = max(rows, key=lambda r: r[date_key])
    recent = [r for r in rows if r[date_key] >= "2026-09-01"]
    return {"runs90d": len(recent), "failed90d": sum(r[status_key].upper() == "FAILED" for r in recent), "lastRun": last[date_key],
            "lastStatus": last[status_key].upper(), "lastInfo": last.get("ADDITIONAL_INFO") or last.get("NOTE") or None,
            "history": [{"at": r[date_key], "status": r[status_key].upper(), "info": r.get("ADDITIONAL_INFO") or r.get("NOTE") or "",
                         "task": r.get("TASK_NAME")} for r in sorted(rows, key=lambda r: r[date_key]) if r in recent or r is last]}


def _disposition(a: Asset, estate: Estate, runs: dict[str, Any] | None) -> tuple[str, str]:
    callers = [b for b in estate.assets.values() if a.id in b.calls]
    if a.kind == "job" and not a.meta.get("enabled") and runs and runs["runs90d"] == 0:
        return "RETIRE", f"Disabled; last run {runs['lastRun'] or 'never'} {runs['lastStatus'] or ''}. {runs['lastInfo'] or ''}".strip()
    if a.kind == "package" and callers and all(c.kind == "job" and _disposition(c, estate, _runs(c, estate))[0] == "RETIRE" for c in callers):
        return "RETIRE", f"Only called by retired job(s) {', '.join(c.id for c in callers)}."
    if a.kind == "job" and a.id == "KCV_PURGE_RUN_LOG":
        return "RETIRE", "Housekeeping for ETL_RUN_LOG, which is replaced by the pipeline event log."
    if a.id in ("PKG_ETL_LOG", "ETL_RUN_LOG") or a.kind in ("sequence", "type"):
        return "REPLACE", "Platform-native equivalent (event log / identity / set-based SQL)."
    if a.kind == "table" and a.id.startswith("STG_"):
        return "RETIRE", "Staging table between PowerCenter and PL/SQL; replaced by bronze/silver tables."
    if a.kind == "table":
        return "MIGRATE", "One-time unload as of the 2026-11-29 close (bronze_kcv_" + a.id.lower() + ")."
    if a.kind in ("job", "workflow", "paramfile") or a.id == "PKG_DAILY_CLOSE":
        return "REPLATFORM", "Orchestration moves to a Lakeflow Job / pipeline DAG."
    return "CONVERT", "Business logic; rewrite as Lakeflow declarative SQL."


def _lineage(estate: Estate) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []

    def node(key: str, label: str, kind: str) -> None:
        nodes.setdefault(key, {"id": key, "label": label, "kind": kind})

    for a in estate.assets.values():
        if a.kind in ("sequence", "type", "paramfile"):
            continue
        node(a.key, a.name if a.kind != "table" else a.id, a.kind)
        for t in a.reads:
            k = f"table:{t}" if f"table:{t}" in estate.assets else next((x.key for x in estate.assets.values() if x.id == t), f"table:{t}")
            node(k, t, k.split(":")[0])
            edges.append({"from": k, "to": a.key, "kind": "reads"})
        for t in a.writes:
            node(f"table:{t}", t, "table")
            edges.append({"from": a.key, "to": f"table:{t}", "kind": "writes"})
        for c in a.calls:
            target = next((x for x in estate.assets.values() if x.id == c and x.kind != "paramfile"), None)
            if target:
                edges.append({"from": a.key, "to": target.key, "kind": "calls"})
    for m in estate.of("mapping"):
        for s in m.meta["sources"]:
            node(f"file:{s}", s, "file")
            edges.append({"from": f"file:{s}", "to": m.key, "kind": "reads"})
    for c in estate.ops["downstream_consumers"]:
        k = f"consumer:{c['CONSUMER']}"
        node(k, c["CONSUMER"], "consumer")
        src = next((x.key for x in estate.assets.values() if x.id == c["OBJECT_NAME"]), f"table:{c['OBJECT_NAME']}")
        edges.append({"from": src, "to": k, "kind": "feeds"})
        nodes[k].update(type=c["CONSUMER_TYPE"], owner=c["OWNER"], lastAccess=c["LAST_ACCESS"], access90d=int(c["ACCESS_COUNT_90D"]))
    seen, uniq = set(), []
    for e in edges:
        if (e["from"], e["to"]) not in seen and e["from"] != e["to"]:
            seen.add((e["from"], e["to"]))
            uniq.append(e)
    return {"nodes": sorted(nodes.values(), key=lambda n: n["id"]), "edges": uniq}


def _close_steps(estate: Estate) -> list[dict[str, Any]]:
    """The nightly chain as it actually runs: PowerCenter workflow tasks, then PKG_DAILY_CLOSE steps in order."""
    steps: list[dict[str, Any]] = []
    wf = estate.assets.get("workflow:wf_KCV_DAILY_LOAD")
    if wf:
        steps.append({"id": "wf:start", "label": "wf_KCV_DAILY_LOAD 05:30", "kind": "workflow", "dependsOn": []})
        for t in wf.meta["tasks"]:
            if t["type"] == "Start":
                continue
            steps.append({"id": f"wf:{t['name']}", "label": t["name"], "kind": "command", "dependsOn": ["wf:start"], "detail": t["command"]})
        for s in wf.meta["sessions"]:
            deps = [f"wf:{li['from']}" if li["from"] != "Start" else "wf:start" for li in wf.meta["links"] if li["to"] == s["name"]]
            steps.append({"id": f"wf:{s['name']}", "label": s["name"], "kind": "session", "dependsOn": deps, "asset": f"mapping:{s['mapping']}"})
    close = estate.assets.get("package:PKG_DAILY_CLOSE")
    if close:
        prev = [s["id"] for s in steps if s["kind"] == "session"]
        steps.append({"id": "job:KCV_DAILY_CLOSE", "label": "KCV_DAILY_CLOSE 06:30", "kind": "job", "dependsOn": prev, "asset": "job:KCV_DAILY_CLOSE",
                      "detail": "Time-based: assumes the 05:30 workflow finished (no dependency is enforced)."})
        body = close.source.split("PACKAGE BODY", 1)[-1]
        last = "job:KCV_DAILY_CLOSE"
        for m in re.finditer(r"l_step\s*:=\s*'(\w+)';(.*?)pkg_etl_log\.end_step", body, re.S | re.I):
            call = next((c for c in re.finditer(r"(pkg_\w+\.\w+|DBMS_MVIEW\.REFRESH)\s*\(([^;]*)\)", m.group(2), re.I)
                         if not c.group(1).lower().startswith("pkg_etl_log")), None)
            pkg = call.group(1).split(".")[0].upper() if call else ""
            steps.append({"id": f"step:{m.group(1)}", "label": m.group(1), "kind": "step", "dependsOn": [last],
                          "detail": call.group(0) if call else "", "asset": f"package:{pkg}" if pkg.startswith("PKG_") else "mview:MV_MODEL_QUALITY"})
            last = f"step:{m.group(1)}"
    return steps


def build_inventory(estate: Estate, run_date: str) -> dict[str, Any]:
    items = []
    for a in estate.assets.values():
        runs = _runs(a, estate)
        disposition, reason = _disposition(a, estate, runs)
        flags = _flags(a)
        consumers = [c for c in estate.ops["downstream_consumers"] if c["OBJECT_NAME"] == a.id]
        items.append({
            "key": a.key, "kind": a.kind, "id": a.id, "name": a.name, "file": a.file, "line": a.line,
            "lines": a.source.count("\n") + 1, "reads": sorted(a.reads), "writes": sorted(a.writes), "calls": sorted(a.calls),
            "calledBy": sorted(b.key for b in estate.assets.values() if a.id in b.calls),
            "flags": flags, "disposition": disposition, "reason": reason, "target": TARGETS.get(a.key), "runs": runs,
            "consumers": [{"name": c["CONSUMER"], "type": c["CONSUMER_TYPE"], "owner": c["OWNER"], "lastAccess": c["LAST_ACCESS"],
                           "access90d": int(c["ACCESS_COUNT_90D"])} for c in consumers],
            "meta": a.meta, "source": a.source if a.kind not in ("table", "sequence") else a.source,
        })
    order = ["package", "trigger", "view", "mview", "job", "mapping", "workflow", "paramfile", "table", "sequence", "type"]
    items.sort(key=lambda i: (order.index(i["kind"]), i["id"]))
    review = [{"key": i["key"], "kind": i["kind"], "id": i["id"], "name": i["name"], "disposition": i["disposition"],
               "flags": [f for f in i["flags"] if f["severity"] != "info"]}
              for i in items if any(f["severity"] != "info" for f in i["flags"]) and i["disposition"] != "RETIRE"]
    plsql = [i for i in items if i["kind"] in ("package", "trigger", "view", "mview", "type")]
    counts = Counter(i["kind"] for i in items)
    flag_counts: dict[str, int] = defaultdict(int)
    for i in items:
        for f in i["flags"]:
            flag_counts[f["flag"]] += 1
    return {
        "system": "Exadata X9M · KCV schema · PowerCenter 10.5 (REP_KCV_PROD)", "runDate": run_date, "snapshotAsOf": "2026-11-29",
        "counts": {"packages": counts["package"], "subprograms": sum(len(i["meta"].get("subprograms", [])) for i in items),
                   "plsqlLines": sum(i["lines"] for i in plsql), "triggers": counts["trigger"], "views": counts["view"] + counts["mview"],
                   "schedulerJobs": counts["job"], "tables": counts["table"], "mappings": counts["mapping"], "workflows": counts["workflow"]},
        "dispositionSummary": dict(sorted(Counter(i["disposition"] for i in items).items())),
        "flagSummary": dict(sorted(flag_counts.items())),
        "assets": items, "reviewQueue": review, "lineage": _lineage(estate), "closeChain": _close_steps(estate),
    }

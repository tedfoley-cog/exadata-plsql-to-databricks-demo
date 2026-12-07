"""Build the KCV schema in an Oracle container, replay one nightly close, and capture golden outputs.

    KCV_ORACLE_DSN=localhost:1521/FREEPDB1 KCV_ORACLE_USER=KCV KCV_ORACLE_PASSWORD=... python tools/oracle_golden.py

exadata_snapshot/ is the cutover copy of every table after the 2026-11-29 close (what Databricks starts from).
golden/ is the state after Oracle runs the 2026-11-30 close; the Databricks pipeline must reproduce it from the snapshot
plus the 2026-11-30 landing files. Both are committed so the migration can be reconciled without Oracle.
"""
from __future__ import annotations

import csv
import os
import re
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import oracledb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import informatica_emulator as infa  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ORA, SEED, LANDING, GOLDEN = ROOT / "oracle", ROOT / "seed", ROOT / "landing", ROOT / "golden"
SNAPSHOT = ROOT / "exadata_snapshot"
SNAPSHOT_TABLES = ["plants", "suppliers", "parts", "bom_lines", "vehicle_models", "dealers", "fx_rates", "vehicles", "production_orders",
                   "prod_confirmations", "warranty_claims", "claim_rejects", "plant_shift_kpi", "warranty_accrual", "material_requirements"]
RUN_DATE = date(2026, 11, 30)
HIST_LOAD = datetime(2026, 11, 29, 5, 40)

DDL_ORDER = [
    ("schema/01_tables.sql", ";"), ("schema/02_sequences.sql", ";"), ("types/t_bom_node.sql", "/"),
    ("packages/pkg_etl_log.sql", "/"), ("packages/pkg_fx.sql", "/"), ("packages/pkg_mes.sql", "/"),
    ("packages/pkg_warranty.sql", "/"), ("packages/pkg_mrp.sql", "/"), ("packages/pkg_dealer_extract.sql", "/"),
    ("triggers/trg_warranty_claims_biu.sql", "/"), ("views/v_warranty_claim_detail.sql", ";"),
    ("mviews/mv_model_quality.sql", ";"), ("packages/pkg_daily_close.sql", "/"), ("jobs/scheduler_jobs.sql", "/"),
]

GOLDEN_QUERIES = {
    "plant_shift_kpi": "SELECT * FROM plant_shift_kpi ORDER BY prod_day, plant_code, shift_code",
    "warranty_accrual": "SELECT * FROM warranty_accrual ORDER BY period_month, model_code",
    "material_requirements": "SELECT * FROM material_requirements ORDER BY plant_code, need_week, part_no",
    "warranty_claims": "SELECT claim_ref, vin, part_no, failure_date, claim_date, labor_hrs, parts_cost, currency, dealer_code, defect,"
                       " status, parts_cost_try, labor_cost_try, created_at, updated_at FROM warranty_claims ORDER BY claim_ref",
    "claim_rejects": "SELECT claim_ref, vin, raw_failure_date, raw_claim_date, raw_parts_cost, reject_reason, src_file"
                     " FROM claim_rejects ORDER BY claim_ref",
    "prod_confirmations": "SELECT conf_id, order_id, work_center, conf_ts, good_qty, scrap_qty, scrap_reason FROM prod_confirmations ORDER BY conf_id",
    "mv_model_quality": "SELECT * FROM mv_model_quality ORDER BY model_code, claim_month, defect_code",
}


def statements(path: Path, sep: str) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if sep == "/":
        parts = re.split(r"^\s*/\s*$", text, flags=re.M)
    else:
        text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
        parts = text.split(";\n")
    out = []
    for p in parts:
        body = "\n".join(line for line in p.strip().splitlines() if not (sep == "/" and line.startswith("--") and not out and False))
        body = body.strip()
        if body and not all(line.strip().startswith("--") for line in body.splitlines()):
            out.append(body.rstrip(";") if sep == ";" else body)
    return out


def reset(cur) -> None:
    cur.execute("""
        BEGIN
          FOR j IN (SELECT job_name FROM user_scheduler_jobs) LOOP DBMS_SCHEDULER.DROP_JOB(j.job_name, TRUE); END LOOP;
          FOR o IN (SELECT object_name, object_type FROM user_objects
                     WHERE object_type IN ('MATERIALIZED VIEW','VIEW','PACKAGE','TRIGGER','SEQUENCE','TABLE','TYPE')
                     ORDER BY DECODE(object_type,'MATERIALIZED VIEW',1,'VIEW',2,'PACKAGE',3,'TRIGGER',4,'SEQUENCE',5,'TABLE',6,'TYPE',7),
                              object_name DESC) LOOP
            BEGIN
              EXECUTE IMMEDIATE 'DROP ' || o.object_type || ' ' || o.object_name ||
                CASE o.object_type WHEN 'TABLE' THEN ' CASCADE CONSTRAINTS PURGE' WHEN 'TYPE' THEN ' FORCE' END;
            EXCEPTION WHEN OTHERS THEN NULL;
            END;
          END LOOP;
        END;""")


def build(cur) -> None:
    for rel, sep in DDL_ORDER:
        for stmt in statements(ORA / rel, sep):
            cur.execute(stmt)
    cur.execute("BEGIN FOR j IN (SELECT job_name FROM user_scheduler_jobs) LOOP DBMS_SCHEDULER.DISABLE(j.job_name, TRUE); END LOOP; END;")
    cur.execute("SELECT object_name, object_type FROM user_objects WHERE status = 'INVALID'")
    invalid = cur.fetchall()
    if invalid:
        for name, typ in invalid:
            cur.execute("SELECT line, text FROM user_errors WHERE name = :n ORDER BY sequence", n=name)
            print(typ, name, cur.fetchall())
        raise SystemExit("invalid objects")


def _seed(name: str, delimiter: str = ",") -> list[dict]:
    with (SEED / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=delimiter))


def _conv(v: str, col: str):
    if v == "":
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return datetime.fromisoformat(v)
    if re.fullmatch(r"-?\d+(\.\d+)?", v) and col not in ("PART_NO", "DEALER_CODE", "VIN"):
        return Decimal(v)
    return v


def insert(cur, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    cols = list(rows[0])
    cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + str(i + 1) for i in range(len(cols)))})",
                    [[r[c] for c in cols] for r in rows])


def load_reference(cur) -> None:
    for table, file in [("plants", "plants.csv"), ("suppliers", "suppliers.csv"), ("parts", "parts.csv"), ("bom_lines", "bom_lines.csv"),
                        ("vehicle_models", "vehicle_models.csv"), ("dealers", "dealers.csv"), ("fx_rates", "fx_rates.csv"),
                        ("vehicles", "vehicles.csv"), ("production_orders", "production_orders.csv")]:
        insert(cur, table, [{k: _conv(v, k) for k, v in r.items()} for r in _seed(file)])


def run(conn) -> None:
    cur = conn.cursor()
    reset(cur)
    build(cur)
    load_reference(cur)
    vins = {r["VIN"]: r["MODEL_CODE"] for r in _seed("vehicles.csv")}

    # ---- history: everything up to the 2026-11-29 close, replayed through the same packages
    insert(cur, "stg_prod_confirmations", infa.mes_confirmations(SEED / "prod_confirmations_hist.csv"))
    cur.callfunc("pkg_mes.load_confirmations", int, [0])
    good, bad = infa.dealer_claims(SEED / "warranty_claims_hist.csv", vins, dealer_format=False, load_ts=HIST_LOAD)
    assert not bad, bad[:3]
    insert(cur, "stg_warranty_claims", good)
    cur.callfunc("pkg_warranty.merge_claims", int, [datetime(2026, 11, 29)])
    cur.callproc("pkg_mes.build_shift_kpi", [datetime(2026, 11, 1), datetime(2026, 11, 28)])
    for y, m in [(y, m) for y in (2024, 2025, 2026) for m in range(1, 13) if (2024, 10) <= (y, m) <= (2026, 10)]:
        cur.callproc("pkg_warranty.build_accrual", [datetime(y, m, 28)])
    cur.execute("TRUNCATE TABLE stg_prod_confirmations")
    cur.execute("TRUNCATE TABLE stg_warranty_claims")
    conn.commit()
    export(cur, SNAPSHOT, {t: f"SELECT * FROM {t} ORDER BY 1, 2" for t in SNAPSHOT_TABLES})

    # ---- wf_KCV_DAILY_LOAD (PowerCenter) for the 2026-11-30 drop, then the KCV_DAILY_CLOSE job
    insert(cur, "stg_prod_confirmations", infa.mes_confirmations(LANDING / "MES_CONF_20261130.csv"))
    good, bad = infa.dealer_claims(LANDING / "DLR_CLAIMS_20261130.csv", vins)
    insert(cur, "stg_warranty_claims", good)
    insert(cur, "claim_rejects", bad)
    conn.commit()
    cur.callproc("pkg_daily_close.run", [datetime.combine(RUN_DATE, datetime.min.time())])

    cur.execute("SELECT step_name, status, rows_affected FROM etl_run_log WHERE job_name = 'KCV_DAILY_CLOSE' ORDER BY run_id")
    for row in cur.fetchall():
        print("  ", *row)
    export(cur, GOLDEN, GOLDEN_QUERIES)


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d") if v.time() == datetime.min.time() else v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, float):
        return repr(v)
    return str(v)


def export(cur, out: Path, queries: dict[str, str]) -> None:
    out.mkdir(exist_ok=True)
    for name, sql in queries.items():
        cur.execute(sql)
        cols = [d[0].lower() for d in cur.description]
        rows = cur.fetchall()
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows([[_fmt(v) for v in r] for r in rows])
        print(f"{out.name}/{name}.csv  {len(rows)} rows")


def main() -> None:
    oracledb.defaults.fetch_decimals = True
    conn = oracledb.connect(user=os.environ.get("KCV_ORACLE_USER", "KCV"), password=os.environ["KCV_ORACLE_PASSWORD"],
                            dsn=os.environ.get("KCV_ORACLE_DSN", "localhost:1521/FREEPDB1"))
    run(conn)


if __name__ == "__main__":
    main()

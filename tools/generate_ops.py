"""Synthetic operational evidence pulled alongside the code: scheduler history, PowerCenter session log, consumers.

    python tools/generate_ops.py   -> legacy_ops/*.csv (deterministic)
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "legacy_ops"
rnd = random.Random(20261129)
END = date(2026, 11, 29)
DAYS = [END - timedelta(days=i) for i in range(89, -1, -1)]


def _w(name, header, rows):
    OUT.mkdir(exist_ok=True)
    with (OUT / name).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main() -> None:
    sched, sess = [], []
    for d in DAYS:
        start = datetime.combine(d, datetime.min.time()) + timedelta(hours=5, minutes=30)
        late = d in (date(2026, 10, 12), date(2026, 11, 3))
        mes_rows, dlr_rows = rnd.randint(120, 190), rnd.randint(180, 320)
        mes_end = start + timedelta(minutes=rnd.randint(3, 6))
        sess.append(["wf_KCV_DAILY_LOAD", "s_m_MES_CONF_STG", start, mes_end, "Succeeded", mes_rows, mes_rows, 0, ""])
        if late:
            sess.append(["wf_KCV_DAILY_LOAD", "cmd_CHECK_TRAILER", start, start + timedelta(seconds=2), "Failed", 0, 0, 0,
                         "Trailer count mismatch: portal re-sent a partial file"])
            dlr_start = start + timedelta(hours=1, minutes=55)
        else:
            dlr_start = start + timedelta(seconds=3)
        rej = rnd.randint(0, 6)
        sess.append(["wf_KCV_DAILY_LOAD", "s_m_DLR_CLAIMS_STG", dlr_start, dlr_start + timedelta(minutes=rnd.randint(2, 5)), "Succeeded",
                     dlr_rows, dlr_rows - rej, 0, f"{rej} rows routed to CLAIM_REJECTS" if rej else ""])
        close = datetime.combine(d, datetime.min.time()) + timedelta(hours=6, minutes=30)
        if d == date(2026, 10, 30):
            sched.append(["KCV_DAILY_CLOSE", close, "FAILED", "00:00:41", "ORA-20010: No FX rate GBP->TRY on or before 2026-10-30 "
                          "(TCMB feed late after Republic Day) at PKG_FX line 13"])
            sched.append(["KCV_DAILY_CLOSE", close + timedelta(hours=3, minutes=12), "SUCCEEDED", "00:24:05", "manual re-run by ops"])
        elif late:
            sched.append(["KCV_DAILY_CLOSE", close, "SUCCEEDED", f"00:{rnd.randint(17, 22)}:{rnd.randint(10, 59)}",
                          "WARRANTY_MERGE ran before dealer file landed; claims picked up next day"])
        else:
            sched.append(["KCV_DAILY_CLOSE", close, "SUCCEEDED", f"00:{rnd.randint(17, 31)}:{rnd.randint(10, 59)}", ""])
        if d.day == 1:
            sched.append(["KCV_PURGE_RUN_LOG", datetime.combine(d, datetime.min.time()) + timedelta(hours=2), "SUCCEEDED",
                          f"00:00:{rnd.randint(4, 19):02d}", ""])
    sched.append(["KCV_DEALER_STATEMENTS", datetime(2025, 6, 2, 4, 0), "FAILED", "00:00:03",
                  "ORA-29283: invalid file operation: DEALER_OUT -> /mnt/sftp_out (mount removed with SFTP decommission CHG0041877)"])
    sched.sort(key=lambda r: r[1])
    _w("dba_scheduler_job_run_details.csv", ["JOB_NAME", "LOG_DATE", "STATUS", "RUN_DURATION", "ADDITIONAL_INFO"],
       [[r[0], r[1].strftime("%Y-%m-%d %H:%M:%S"), *r[2:]] for r in sched])
    _w("infa_rep_sess_log.csv", ["WORKFLOW_NAME", "TASK_NAME", "START_TIME", "END_TIME", "RUN_STATUS", "SRC_SUCCESS_ROWS",
                                 "TARG_SUCCESS_ROWS", "TARG_FAILED_ROWS", "NOTE"],
       [[*r[:2], r[2].strftime("%Y-%m-%d %H:%M:%S"), r[3].strftime("%Y-%m-%d %H:%M:%S"), *r[4:]] for r in sess])
    _w("downstream_consumers.csv", ["OBJECT_NAME", "CONSUMER", "CONSUMER_TYPE", "OWNER", "LAST_ACCESS", "ACCESS_COUNT_90D"], [
        ["MV_MODEL_QUALITY", "Quality Council - Model Defect Trend", "OBIEE report", "quality.council@kcv.example", "2026-11-29", 412],
        ["WARRANTY_ACCRUAL", "Month-end warranty accrual posting (SAP S/4 FI)", "ODI interface", "finance.close@kcv.example", "2026-10-31", 3],
        ["WARRANTY_ACCRUAL", "Warranty Cost Pack", "Excel / ODBC", "aftersales.controlling@kcv.example", "2026-11-27", 38],
        ["MATERIAL_REQUIREMENTS", "Supplier call-off export", "PL/SQL extract (supplier portal)", "supply.chain@kcv.example", "2026-11-29", 90],
        ["PLANT_SHIFT_KPI", "Andon shift board BRS / MNS", "Grafana (Oracle datasource)", "plant.it@kcv.example", "2026-11-29", 25811],
        ["V_WARRANTY_CLAIM_DETAIL", "Ad-hoc analysis (5 named Toad users)", "Direct SQL", "aftersales.analytics@kcv.example", "2026-11-26", 147],
        ["WARRANTY_CLAIMS", "Dealer portal claim status API", "REST via ORDS", "dealer.portal@kcv.example", "2026-11-29", 61220],
    ])


if __name__ == "__main__":
    main()

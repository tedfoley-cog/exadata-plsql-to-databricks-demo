"""Stand-in for the PowerCenter Integration Service: applies m_MES_CONF_STG and m_DLR_CLAIMS_STG
(see informatica/) to the landing files so the Oracle close can be replayed without PowerCenter.

The logic mirrors the mapping expressions one-to-one; keep the two in step.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

PLANT_UTC_OFFSET_HRS = 3          # $$PLANT_UTC_OFFSET_HRS in wf_KCV_DAILY_LOAD.par
SESSSTARTTIME = datetime(2026, 11, 30, 5, 40, 0)


def _null(s: str | None) -> str | None:
    # PowerCenter writes '' to an Oracle VARCHAR2 target, which Oracle stores as NULL
    return s if s not in (None, "") else None


def mes_confirmations(path: Path, iso_input: bool = True) -> list[dict]:
    rows = []
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            ts = r["CONF_TS_UTC"]
            utc = datetime.strptime(ts[:10] + " " + ts[11:19], "%Y-%m-%d %H:%M:%S")
            rows.append({
                "conf_id": int(r["CONF_ID"]), "order_id": int(r["ORDER_ID"]), "work_center": r["WORK_CENTER"],
                "conf_ts": utc + timedelta(hours=PLANT_UTC_OFFSET_HRS),
                "good_qty": int(r["GOOD_QTY"]), "scrap_qty": int(r["SCRAP_QTY"]),
                "scrap_reason": _null(r["SCRAP_REASON"]), "src_file": path.name, "load_ts": SESSSTARTTIME,
            })
    return rows


def _to_date(s: str, fmt: str) -> datetime | None:
    try:
        return datetime.strptime(s.strip(), fmt)
    except ValueError:
        return None


def _tr_decimal(s: str, scale: int) -> Decimal | None:
    # TO_DECIMAL(REPLACE_STR(0, REPLACE_STR(0, s, '.', ''), ',', '.'), scale)
    try:
        return Decimal(s.replace(".", "").replace(",", ".")).quantize(Decimal(1).scaleb(-scale))
    except InvalidOperation:
        return None


def dealer_claims(path: Path, known_vins: dict[str, str], dealer_format: bool = True,
                  load_ts: datetime = SESSSTARTTIME) -> tuple[list[dict], list[dict]]:
    """Returns (stg_warranty_claims rows, claim_rejects rows). dealer_format=False reads the ISO history extract."""
    delim, dfmt = (";", "%d.%m.%Y") if dealer_format else (",", "%Y-%m-%d")
    good, bad = [], []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh, delimiter=delim)
        header = next(reader)
        for raw in reader:
            if raw[0] == "TRL":                                   # FIL_DROP_TRAILER
                continue
            r = dict(zip(header, raw, strict=True))
            fail, claim = _to_date(r["FAILURE_DATE"], dfmt), _to_date(r["CLAIM_DATE"], dfmt)
            if dealer_format:
                cost, hrs = _tr_decimal(r["PARTS_COST"], 2), _tr_decimal(r["LABOR_HRS"], 1)
            else:
                cost, hrs = Decimal(r["PARTS_COST"]).quantize(Decimal("0.01")), Decimal(r["LABOR_HRS"]).quantize(Decimal("0.1"))
            model = known_vins.get(r["VIN"])                       # LKP_VEHICLE
            reason = ("BAD_DATE" if fail is None or claim is None else
                      "FAILURE_AFTER_CLAIM" if fail > claim else
                      "NEGATIVE_COST" if cost is None or cost < 0 else
                      "UNKNOWN_VIN" if model is None else None)
            if reason:
                bad.append({"claim_ref": r["CLAIM_REF"], "vin": r["VIN"], "raw_failure_date": r["FAILURE_DATE"],
                            "raw_claim_date": r["CLAIM_DATE"], "raw_parts_cost": r["PARTS_COST"], "reject_reason": reason,
                            "src_file": path.name, "load_ts": load_ts})
                continue
            good.append({"claim_ref": r["CLAIM_REF"], "vin": r["VIN"], "part_no": r["PART_NO"], "failure_date": fail,
                         "claim_date": claim, "labor_hrs": hrs, "parts_cost": cost, "currency": r["CURRENCY"],
                         "dealer_code": _null(r["DEALER_CODE"].strip().upper()), "defect": _null(r["DEFECT"]),
                         "status": r["STATUS"], "model_code": model, "src_file": path.name, "load_ts": load_ts})
    return good, bad

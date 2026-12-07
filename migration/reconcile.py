"""Reconcile: Oracle golden outputs (golden/*.csv) vs Databricks gold tables (build/spark-warehouse/<target>)."""
from __future__ import annotations

import json
import math
import re
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .config import Settings

PASS, FAIL, PENDING = "PASS", "FAIL", "PENDING"
SAMPLE_LIMIT = 15
NUMERIC = re.compile(r"-?\d+(\.\d+)?([eE]-?\d+)?")
TS_SPACE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def load_map(settings: Settings) -> dict[str, Any]:
    return yaml.safe_load(settings.migration_map.read_text(encoding="utf-8"))


def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA or v is pd.NaT or v == ""


def canon(v: Any) -> Any:
    if _blank(v):
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        return v.strftime("%Y-%m-%d") if (v.hour, v.minute, v.second) == (0, 0, 0) else v.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, str):
        if NUMERIC.fullmatch(v):
            return float(v)
        if TS_SPACE.match(v):
            return v.replace(" ", "T")
    return v


def key_value(v: Any) -> str | None:
    c = canon(v)
    if c is None:
        return None
    if isinstance(c, float) and c.is_integer():
        return str(int(c))
    return str(c)


def values_equal(a: Any, b: Any, tol: dict[str, float]) -> bool:
    a, b = canon(a), canon(b)
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= max(tol["abs"], tol["rel"] * abs(float(b)))
    return str(a) == str(b)


def _jsonable(v: Any) -> Any:
    v = canon(v)
    return None if isinstance(v, float) and (math.isnan(v) or math.isinf(v)) else v


def reconcile_output(name: str, spec: dict[str, Any], settings: Settings, tol: dict[str, float]) -> dict[str, Any]:
    result: dict[str, Any] = {"name": name, "oracle": spec.get("oracle"), "target": spec["target"], "keys": spec["keys"], "status": PENDING}
    golden_path = (settings.golden_dir / f"{name}.csv").resolve()
    if not golden_path.is_relative_to(settings.golden_dir.resolve()) or not golden_path.exists():
        result.update(status=FAIL, message=f"Golden output `{name}.csv` not found.")
        return result
    oracle = pd.read_csv(golden_path, dtype=str, keep_default_na=False)
    result["oracleRows"] = int(len(oracle))
    table_dir = settings.warehouse_dir / spec["target"]
    if not table_dir.exists() or not any(table_dir.glob("*.parquet")):
        result["message"] = f"Gold table `{spec['target']}` not built yet."
        return result
    target = pd.read_parquet(table_dir)
    oracle.columns = [c.lower() for c in oracle.columns]
    target.columns = [c.lower() for c in target.columns]
    keys = [k.lower() for k in spec["keys"]]
    missing_cols = [c for c in oracle.columns if c not in target.columns]
    result.update({"targetRows": int(len(target)), "missingColumns": missing_cols,
                   "extraColumns": [c for c in target.columns if c not in oracle.columns]})
    if any(k not in target.columns for k in keys):
        result.update(status=FAIL, message=f"Key column(s) missing in target: {[k for k in keys if k not in target.columns]}")
        return result
    for frame in (oracle, target):
        for k in keys:
            frame[k] = frame[k].map(key_value)
    dup_o, dup_t = int(oracle.duplicated(keys).sum()), int(target.duplicated(keys).sum())
    merged = oracle.merge(target, on=keys, how="outer", suffixes=("__ora", "__dbx"), indicator=True)
    only_ora, only_dbx = merged[merged["_merge"] == "left_only"], merged[merged["_merge"] == "right_only"]
    both = merged[merged["_merge"] == "both"]
    col_tol = {k.lower(): float(v) for k, v in (spec.get("column_tolerance") or {}).items()}
    col_mismatch: dict[str, int] = {}
    samples: list[dict[str, Any]] = []
    bad = pd.Series(False, index=both.index)
    for c in [c for c in oracle.columns if c in target.columns and c not in keys]:
        ctol = {"abs": max(tol["abs"], col_tol.get(c, 0.0)), "rel": tol["rel"]}
        neq = pd.Series([not values_equal(a, b, ctol) for a, b in zip(both[f"{c}__ora"], both[f"{c}__dbx"], strict=True)], index=both.index)
        if int(neq.sum()):
            col_mismatch[c] = int(neq.sum())
            bad |= neq
            for idx in neq[neq].index[: max(0, SAMPLE_LIMIT - len(samples))]:
                samples.append({"key": {k: both.at[idx, k] for k in keys}, "column": c,
                                "oracle": _jsonable(both.at[idx, f"{c}__ora"]), "databricks": _jsonable(both.at[idx, f"{c}__dbx"])})
    for frame, side in ((only_ora, "missing_in_databricks"), (only_dbx, "extra_in_databricks")):
        for _, row in frame.head(max(0, SAMPLE_LIMIT - len(samples))).iterrows():
            samples.append({"key": {k: row[k] for k in keys}, "column": "(row)", "oracle": side == "missing_in_databricks",
                            "databricks": side == "extra_in_databricks"})
    ok = not (len(only_ora) or len(only_dbx) or col_mismatch or missing_cols or dup_o or dup_t)
    result.update({
        "status": PASS if ok else FAIL, "matchedRows": int(len(both) - bad.sum()), "mismatchedRows": int(bad.sum()),
        "missingInDatabricks": int(len(only_ora)), "extraInDatabricks": int(len(only_dbx)), "duplicateKeys": {"oracle": dup_o, "databricks": dup_t},
        "columnMismatches": col_mismatch, "samples": samples,
        "message": "Row-for-row match within tolerance." if ok else "Differences found; see samples.",
    })
    return result


def reconcile(settings: Settings) -> dict[str, Any]:
    spec = load_map(settings)
    tol = {"abs": float(spec["tolerance"]["abs"]), "rel": float(spec["tolerance"]["rel"])}
    outputs = [reconcile_output(name, s, settings, tol) for name, s in spec["outputs"].items()]
    summary = {st: sum(o["status"] == st for o in outputs) for st in (PASS, FAIL, PENDING)}
    return {"runDate": spec.get("run_date"), "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "summary": summary, "outputs": outputs}


def write_reports(rec: dict[str, Any], reports_dir: Path) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "reconciliation.json").write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    lines = [f"# Reconciliation — run date {rec['runDate']}", "", f"Summary: {rec['summary']}", "",
             "| Output | Gold table | Status | Oracle rows | Databricks rows | Mismatched | Missing | Extra |", "|---|---|---|---|---|---|---|---|"]
    for o in rec["outputs"]:
        lines.append(f"| {o['name']} | {o['target']} | {o['status']} | {o.get('oracleRows', '')} | {o.get('targetRows', '')} | "
                     f"{o.get('mismatchedRows', '')} | {o.get('missingInDatabricks', '')} | {o.get('extraInDatabricks', '')} |")
    (reports_dir / "reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

from decimal import Decimal

import pandas as pd
import pytest

from migration.reconcile import key_value, reconcile, values_equal

TOL = {"abs": 0.005, "rel": 0.0}


@pytest.mark.parametrize("a,b,eq", [
    (1, 1.0, True), ("14.03", Decimal("14.03"), True), ("14.03", 14.02, False), (None, None, True), (None, 0, False),
    ("2026-11-30", pd.Timestamp("2026-11-30"), True), ("2026-11-29 06:12:00", pd.Timestamp("2026-11-29 06:12:00"), True),
    ("DPL019", "dpl019", False),
])
def test_values_equal(a, b, eq):
    assert values_equal(a, b, TOL) is eq


def test_key_values_are_type_insensitive():
    assert key_value("7000001") == key_value(7000001) == "7000001"
    assert key_value(pd.Timestamp("2026-11-01")) == key_value("2026-11-01")


def test_day_zero_is_all_pending(sandbox):
    rep = reconcile(sandbox)
    assert rep["summary"] == {"PASS": 0, "FAIL": 0, "PENDING": 7}


def test_mismatch_and_missing_rows_fail(sandbox):
    df = pd.read_csv(sandbox.golden_dir / "warranty_accrual.csv", dtype=str)
    df.columns = [c.lower() for c in df.columns]
    df["accrual_try"] = df["accrual_try"].astype(float)
    df.loc[0, "accrual_try"] += 1
    df = df.iloc[:-1]
    out = sandbox.warehouse_dir / "gold_warranty_accrual"
    out.mkdir(parents=True)
    df.to_parquet(out / "part-0.parquet")
    item = next(o for o in reconcile(sandbox)["outputs"] if o["name"] == "warranty_accrual")
    assert item["status"] == "FAIL" and item["missingInDatabricks"] == 1 and item["columnMismatches"] == {"accrual_try": 1}
    assert item["samples"]


def test_exact_copy_passes(sandbox):
    df = pd.read_csv(sandbox.golden_dir / "claim_rejects.csv", dtype=str)
    out = sandbox.warehouse_dir / "gold_claim_rejects"
    out.mkdir(parents=True)
    df.to_parquet(out / "part-0.parquet")
    item = next(o for o in reconcile(sandbox)["outputs"] if o["name"] == "claim_rejects")
    assert item["status"] == "PASS" and item["matchedRows"] == 4

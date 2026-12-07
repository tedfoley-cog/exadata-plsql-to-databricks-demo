import shutil

import pytest


@pytest.mark.skipif(shutil.which("java") is None, reason="needs Java for local Spark")
def test_day_zero_pipeline_builds_bronze_only(sandbox):
    from migration.pipeline import run_pipeline
    from migration.reconcile import reconcile

    status = run_pipeline(sandbox)
    assert status["ok"], status["errors"]
    tables = {f["table"] for f in status["flows"]}
    assert {"bronze_mes_conf", "bronze_dlr_claims", "bronze_kcv_warranty_claims", "bronze_kcv_fx_rates"} <= tables
    assert not any(t.startswith("gold_") for t in tables)
    assert reconcile(sandbox)["summary"]["PENDING"] == 7

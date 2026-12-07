from migration.estate import strip_sql_comments


def by_key(inventory, key):
    return next(a for a in inventory["assets"] if a["key"] == key)


def test_comment_stripping_keeps_quoted_dashes():
    assert strip_sql_comments("SELECT 'a--b' x -- note\nFROM t") == "SELECT 'a--b' x \nFROM t"


def test_estate_counts(inventory):
    c = inventory["counts"]
    assert (c["packages"], c["triggers"], c["schedulerJobs"], c["mappings"], c["workflows"]) == (7, 1, 3, 2, 1)
    assert c["tables"] == 18 and c["subprograms"] >= 12


def test_package_dependencies(estate):
    mrp = estate.assets["package:PKG_MRP"]
    assert {"BOM_LINES", "PARTS", "PRODUCTION_ORDERS"} <= mrp.reads and mrp.writes == {"MATERIAL_REQUIREMENTS"}
    assert [s["name"] for s in mrp.meta["subprograms"] if s["recursive"]] == ["EXPLODE_NODE"]
    assert estate.assets["package:PKG_WARRANTY"].calls == {"PKG_FX"}
    assert estate.assets["mapping:m_DLR_CLAIMS_STG"].writes == {"STG_WARRANTY_CLAIMS", "CLAIM_REJECTS"}


def test_scheduler_jobs_parse_full_action(estate):
    job = estate.assets["job:KCV_DAILY_CLOSE"]
    assert job.meta["action"] == "BEGIN pkg_daily_close.run(TRUNC(SYSDATE)); END;"
    assert job.meta["enabled"] is True and estate.assets["job:KCV_DEALER_STATEMENTS"].meta["enabled"] is False


def test_dispositions_use_run_history(inventory):
    assert by_key(inventory, "job:KCV_DEALER_STATEMENTS")["disposition"] == "RETIRE"
    assert by_key(inventory, "package:PKG_DEALER_EXTRACT")["disposition"] == "RETIRE"
    assert by_key(inventory, "table:STG_WARRANTY_CLAIMS")["disposition"] == "RETIRE"
    assert by_key(inventory, "package:PKG_MRP")["disposition"] == "CONVERT"
    close = by_key(inventory, "job:KCV_DAILY_CLOSE")["runs"]
    assert close["failed90d"] == 1 and "ORA-20010" in next(h["info"] for h in close["history"] if h["status"] == "FAILED")


def test_flag_lines_point_at_the_construct(inventory):
    for key, flag, needle in [("package:PKG_WARRANTY", "ADD_MONTHS_EOM", "ADD_MONTHS"), ("package:PKG_FX", "KEEP_DENSE_RANK", "KEEP"),
                              ("trigger:TRG_WARRANTY_CLAIMS_BIU", "ROW_TRIGGER", "FOR EACH ROW"),
                              ("package:PKG_MRP", "RECURSION", "explode_node")]:
        a = by_key(inventory, key)
        f = next(f for f in a["flags"] if f["flag"] == flag)
        lines = a["source"].split("\n")
        assert all(needle.lower() in lines[n - 1].lower() for n in f["lines"]), (key, flag, f["lines"])


def test_review_queue_excludes_retired(inventory):
    keys = {r["key"] for r in inventory["reviewQueue"]}
    assert "package:PKG_MRP" in keys and "mapping:m_DLR_CLAIMS_STG" in keys
    assert "package:PKG_DEALER_EXTRACT" not in keys


def test_close_chain_order(inventory):
    steps = [s["label"] for s in inventory["closeChain"] if s["kind"] == "step"]
    assert steps == ["MES_CONFIRMATIONS", "WARRANTY_MERGE", "SHIFT_KPI", "WARRANTY_ACCRUAL", "MRP_EXPLOSION", "MV_REFRESH"]
    assert next(s for s in inventory["closeChain"] if s["label"] == "SHIFT_KPI")["asset"] == "package:PKG_MES"


def test_lineage_reaches_consumers(inventory):
    edges = {(e["from"], e["to"]) for e in inventory["lineage"]["edges"]}
    assert ("file:DLR_CLAIMS", "mapping:m_DLR_CLAIMS_STG") in edges or any(f.startswith("file:") and t == "mapping:m_DLR_CLAIMS_STG" for f, t in edges)
    assert any(t.startswith("consumer:") for _, t in edges)


def test_run_history_covers_the_full_90_days(inventory):
    wf = by_key(inventory, "workflow:wf_KCV_DAILY_LOAD")["runs"]
    assert len({h["at"][:10] for h in wf["history"]}) == 90
    dealer = by_key(inventory, "job:KCV_DEALER_STATEMENTS")["runs"]
    assert [h["status"] for h in dealer["history"]] == ["FAILED"]

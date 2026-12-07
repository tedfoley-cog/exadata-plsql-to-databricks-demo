"""Bronze landing for the Kestrel Commercial Vehicles (KCV) daily close.

Locally this reads committed CSVs. On Databricks the same bronze tables come from:
  * bronze_kcv_<table>   one-time cutover unload of the Exadata KCV schema as of the 2026-11-29 close
                         (Lakehouse Federation / Lakeflow Connect for Oracle), then retired.
  * bronze_mes_conf      Auto Loader on the MES drop folder (replaces PowerCenter s_m_MES_CONF_STG's reader).
  * bronze_dlr_claims    Auto Loader on the dealer-portal drop folder (replaces s_m_DLR_CLAIMS_STG's reader).
The two feeds are landed exactly as delivered (all strings, trailer row included): parsing them is part of the
migration, not of ingestion.
"""
from pyspark import pipelines as dp
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

spark = SparkSession.active()
SNAPSHOT = spark.conf.get("kcv.snapshot_dir", "exadata_snapshot")
LANDING = spark.conf.get("kcv.landing_dir", "landing")
RUN_DATE = spark.conf.get("kcv.run_date", "2026-11-30")

SNAPSHOT_TABLES = {
    "plants": "plant_code string, plant_name string, country string, timezone string",
    "suppliers": "supplier_id int, supplier_name string, country string, currency string",
    "parts": "part_no string, description string, part_type string, uom string, std_cost decimal(14,4), cost_ccy string, supplier_id int",
    "bom_lines": "parent_part_no string, child_part_no string, qty_per decimal(12,4), scrap_pct decimal(5,2), eff_from date, eff_to date",
    "vehicle_models": "model_code string, model_name string, top_part_no string, plant_code string, warranty_months int",
    "dealers": "dealer_code string, dealer_name string, country string, region string",
    "fx_rates": "rate_date date, from_ccy string, to_ccy string, rate decimal(18,6)",
    "vehicles": "vin string, model_code string, plant_code string, build_date date, market string, selling_dealer string",
    "production_orders": "order_id int, plant_code string, model_code string, planned_qty int, sched_start date, sched_end date, status string",
    "prod_confirmations": "conf_id bigint, order_id int, work_center string, conf_ts timestamp, good_qty int, scrap_qty int, "
                          "scrap_reason string, load_run_id bigint",
    "warranty_claims": "claim_id bigint, claim_ref string, vin string, part_no string, failure_date date, claim_date date, "
                       "labor_hrs decimal(6,1), parts_cost decimal(14,2), currency string, dealer_code string, defect string, "
                       "status string, parts_cost_try decimal(16,2), labor_cost_try decimal(16,2), created_at date, updated_at date",
    "claim_rejects": "claim_ref string, vin string, raw_failure_date string, raw_claim_date string, raw_parts_cost string, "
                     "reject_reason string, src_file string, load_ts timestamp",
    "plant_shift_kpi": "prod_day date, plant_code string, shift_code string, orders_worked int, good_qty int, scrap_qty int, "
                       "scrap_rate_pct decimal(7,3), top_scrap_reason string",
    "warranty_accrual": "period_month date, model_code string, claims_cnt int, approved_cost_try decimal(16,2), "
                        "pending_cost_try decimal(16,2), accrual_try decimal(16,2), vehicles_in_warranty int, claims_per_1000 decimal(9,2)",
    "material_requirements": "run_date date, plant_code string, need_week date, part_no string, part_type string, "
                             "gross_qty decimal(16,4), order_cnt int",
}

FEEDS = {
    "bronze_mes_conf": (f"MES_CONF_{RUN_DATE.replace('-', '')}.csv", ","),
    "bronze_dlr_claims": (f"DLR_CLAIMS_{RUN_DATE.replace('-', '')}.csv", ";"),
}


def _snapshot(table, schema):
    @dp.materialized_view(name=f"bronze_kcv_{table}", comment=f"Exadata KCV.{table.upper()} as of the 2026-11-29 close")
    def _t():
        return (spark.read.option("header", True).option("timestampFormat", "yyyy-MM-dd HH:mm:ss")
                .schema(schema).csv(f"{SNAPSHOT}/{table}.csv"))


def _feed(name, file_name, sep):
    @dp.materialized_view(name=name, comment=f"Raw {file_name} as delivered (strings only)")
    def _t():
        return (spark.read.option("header", True).option("sep", sep).option("inferSchema", False)
                .option("ignoreLeadingWhiteSpace", False).option("ignoreTrailingWhiteSpace", False)
                .csv(f"{LANDING}/{file_name}")
                .withColumn("_src_file", F.lit(file_name)))


for _table, _schema in SNAPSHOT_TABLES.items():
    _snapshot(_table, _schema)
for _name, (_file, _sep) in FEEDS.items():
    _feed(_name, _file, _sep)

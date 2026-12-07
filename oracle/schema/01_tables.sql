-- =============================================================================
-- KCV (Kestrel Commercial Vehicles) — manufacturing / aftersales mart on Exadata
-- Schema owner: KCV      Tablespace: KCV_DATA (HCC QUERY HIGH on history tables)
-- Exported with DBMS_METADATA, storage clauses trimmed for Oracle Free.
-- =============================================================================

CREATE TABLE plants (
    plant_code      VARCHAR2(3)   CONSTRAINT pk_plants PRIMARY KEY,
    plant_name      VARCHAR2(60)  NOT NULL,
    country         VARCHAR2(2)   NOT NULL,
    timezone        VARCHAR2(40)  NOT NULL
);

CREATE TABLE suppliers (
    supplier_id     NUMBER(6)     CONSTRAINT pk_suppliers PRIMARY KEY,
    supplier_name   VARCHAR2(80)  NOT NULL,
    country         VARCHAR2(2)   NOT NULL,
    currency        VARCHAR2(3)   NOT NULL
);

CREATE TABLE parts (
    part_no         VARCHAR2(24)  CONSTRAINT pk_parts PRIMARY KEY,
    description     VARCHAR2(120) NOT NULL,
    part_type       VARCHAR2(8)   NOT NULL CONSTRAINT ck_parts_type CHECK (part_type IN ('MAKE','BUY','PHANTOM')),
    uom             VARCHAR2(3)   DEFAULT 'EA' NOT NULL,
    std_cost        NUMBER(14,4)  DEFAULT 0 NOT NULL,
    cost_ccy        VARCHAR2(3)   DEFAULT 'TRY' NOT NULL,
    supplier_id     NUMBER(6)     CONSTRAINT fk_parts_supplier REFERENCES suppliers
);

CREATE TABLE bom_lines (
    parent_part_no  VARCHAR2(24)  NOT NULL CONSTRAINT fk_bom_parent REFERENCES parts,
    child_part_no   VARCHAR2(24)  NOT NULL CONSTRAINT fk_bom_child REFERENCES parts,
    qty_per         NUMBER(12,4)  NOT NULL,
    scrap_pct       NUMBER(5,2)   DEFAULT 0 NOT NULL,
    eff_from        DATE          NOT NULL,
    eff_to          DATE,                     -- exclusive; NULL = open-ended
    CONSTRAINT pk_bom_lines PRIMARY KEY (parent_part_no, child_part_no, eff_from)
);

CREATE TABLE vehicle_models (
    model_code      VARCHAR2(6)   CONSTRAINT pk_vehicle_models PRIMARY KEY,
    model_name      VARCHAR2(60)  NOT NULL,
    top_part_no     VARCHAR2(24)  NOT NULL CONSTRAINT fk_models_part REFERENCES parts,
    plant_code      VARCHAR2(3)   NOT NULL CONSTRAINT fk_models_plant REFERENCES plants,
    warranty_months NUMBER(3)     NOT NULL
);

CREATE TABLE dealers (
    dealer_code     VARCHAR2(8)   CONSTRAINT pk_dealers PRIMARY KEY,
    dealer_name     VARCHAR2(80)  NOT NULL,
    country         VARCHAR2(2)   NOT NULL,
    region          VARCHAR2(30)  NOT NULL
);

CREATE TABLE fx_rates (
    rate_date       DATE          NOT NULL,
    from_ccy        VARCHAR2(3)   NOT NULL,
    to_ccy          VARCHAR2(3)   NOT NULL,
    rate            NUMBER(18,6)  NOT NULL,
    CONSTRAINT pk_fx_rates PRIMARY KEY (from_ccy, to_ccy, rate_date)
);

CREATE TABLE vehicles (
    vin             VARCHAR2(17)  CONSTRAINT pk_vehicles PRIMARY KEY,
    model_code      VARCHAR2(6)   NOT NULL CONSTRAINT fk_vehicles_model REFERENCES vehicle_models,
    plant_code      VARCHAR2(3)   NOT NULL CONSTRAINT fk_vehicles_plant REFERENCES plants,
    build_date      DATE          NOT NULL,
    market          VARCHAR2(2)   NOT NULL,
    selling_dealer  VARCHAR2(8)   CONSTRAINT fk_vehicles_dealer REFERENCES dealers
);

CREATE TABLE production_orders (
    order_id        NUMBER(10)    CONSTRAINT pk_production_orders PRIMARY KEY,
    plant_code      VARCHAR2(3)   NOT NULL CONSTRAINT fk_po_plant REFERENCES plants,
    model_code      VARCHAR2(6)   NOT NULL CONSTRAINT fk_po_model REFERENCES vehicle_models,
    planned_qty     NUMBER(6)     NOT NULL,
    sched_start     DATE          NOT NULL,
    sched_end       DATE          NOT NULL,
    status          VARCHAR2(10)  NOT NULL CONSTRAINT ck_po_status CHECK (status IN ('PLANNED','RELEASED','CLOSED','CANCELLED'))
);

-- MES confirmations; CONF_TS is plant-local time (Europe/Istanbul), converted by Informatica from UTC
CREATE TABLE prod_confirmations (
    conf_id         NUMBER(12)    CONSTRAINT pk_prod_confirmations PRIMARY KEY,
    order_id        NUMBER(10)    NOT NULL CONSTRAINT fk_conf_order REFERENCES production_orders,
    work_center     VARCHAR2(12)  NOT NULL,
    conf_ts         DATE          NOT NULL,
    good_qty        NUMBER(6)     NOT NULL,
    scrap_qty       NUMBER(6)     NOT NULL,
    scrap_reason    VARCHAR2(30),
    load_run_id     NUMBER(10)
);

CREATE TABLE warranty_claims (
    claim_id        NUMBER(12)    CONSTRAINT pk_warranty_claims PRIMARY KEY,
    claim_ref       VARCHAR2(12)  NOT NULL CONSTRAINT uq_warranty_claims_ref UNIQUE,
    vin             VARCHAR2(17)  NOT NULL CONSTRAINT fk_wc_vehicle REFERENCES vehicles,
    part_no         VARCHAR2(24)  NOT NULL CONSTRAINT fk_wc_part REFERENCES parts,
    failure_date    DATE          NOT NULL,
    claim_date      DATE          NOT NULL,
    labor_hrs       NUMBER(6,1)   NOT NULL,
    parts_cost      NUMBER(14,2)  NOT NULL,
    currency        VARCHAR2(3)   NOT NULL,
    dealer_code     VARCHAR2(8),
    defect          VARCHAR2(60),
    status          VARCHAR2(10)  NOT NULL CONSTRAINT ck_wc_status CHECK (status IN ('APPROVED','PENDING','REJECTED')),
    parts_cost_try  NUMBER(16,2),
    labor_cost_try  NUMBER(16,2),
    created_at      DATE          NOT NULL,
    updated_at      DATE          NOT NULL
);

-- ---------------------------------------------------------------- staging (Informatica targets)
CREATE TABLE stg_warranty_claims (
    claim_ref       VARCHAR2(12),
    vin             VARCHAR2(17),
    part_no         VARCHAR2(24),
    failure_date    DATE,
    claim_date      DATE,
    labor_hrs       NUMBER(6,1),
    parts_cost      NUMBER(14,2),
    currency        VARCHAR2(3),
    dealer_code     VARCHAR2(8),
    defect          VARCHAR2(60),
    status          VARCHAR2(10),
    model_code      VARCHAR2(6),
    src_file        VARCHAR2(60),
    load_ts         DATE
);

CREATE TABLE claim_rejects (
    claim_ref       VARCHAR2(12),
    vin             VARCHAR2(17),
    raw_failure_date VARCHAR2(20),
    raw_claim_date  VARCHAR2(20),
    raw_parts_cost  VARCHAR2(20),
    reject_reason   VARCHAR2(40),
    src_file        VARCHAR2(60),
    load_ts         DATE
);

CREATE TABLE stg_prod_confirmations (
    conf_id         NUMBER(12),
    order_id        NUMBER(10),
    work_center     VARCHAR2(12),
    conf_ts         DATE,
    good_qty        NUMBER(6),
    scrap_qty       NUMBER(6),
    scrap_reason    VARCHAR2(30),
    src_file        VARCHAR2(60),
    load_ts         DATE
);

-- ---------------------------------------------------------------- marts (outputs of the daily close)
CREATE TABLE plant_shift_kpi (
    prod_day        DATE          NOT NULL,
    plant_code      VARCHAR2(3)   NOT NULL,
    shift_code      VARCHAR2(1)   NOT NULL,
    orders_worked   NUMBER(6)     NOT NULL,
    good_qty        NUMBER(8)     NOT NULL,
    scrap_qty       NUMBER(8)     NOT NULL,
    scrap_rate_pct  NUMBER(7,3),
    top_scrap_reason VARCHAR2(30),
    CONSTRAINT pk_plant_shift_kpi PRIMARY KEY (prod_day, plant_code, shift_code)
);

CREATE TABLE warranty_accrual (
    period_month    DATE          NOT NULL,
    model_code      VARCHAR2(6)   NOT NULL,
    claims_cnt      NUMBER(8)     NOT NULL,
    approved_cost_try NUMBER(16,2) NOT NULL,
    pending_cost_try NUMBER(16,2) NOT NULL,
    accrual_try     NUMBER(16,2)  NOT NULL,
    vehicles_in_warranty NUMBER(8) NOT NULL,
    claims_per_1000 NUMBER(9,2),
    CONSTRAINT pk_warranty_accrual PRIMARY KEY (period_month, model_code)
);

CREATE TABLE material_requirements (
    run_date        DATE          NOT NULL,
    plant_code      VARCHAR2(3)   NOT NULL,
    need_week       DATE          NOT NULL,
    part_no         VARCHAR2(24)  NOT NULL,
    part_type       VARCHAR2(8)   NOT NULL,
    gross_qty       NUMBER(16,4)  NOT NULL,
    order_cnt       NUMBER(6)     NOT NULL,
    CONSTRAINT pk_material_requirements PRIMARY KEY (run_date, plant_code, need_week, part_no)
);

CREATE TABLE etl_run_log (
    run_id          NUMBER(10)    CONSTRAINT pk_etl_run_log PRIMARY KEY,
    job_name        VARCHAR2(40)  NOT NULL,
    step_name       VARCHAR2(60),
    run_date        DATE,
    started_at      TIMESTAMP     NOT NULL,
    ended_at        TIMESTAMP,
    status          VARCHAR2(10)  NOT NULL,
    rows_affected   NUMBER,
    message         VARCHAR2(4000)
);

CREATE INDEX ix_conf_ts ON prod_confirmations (conf_ts);
CREATE INDEX ix_wc_claim_date ON warranty_claims (claim_date);
CREATE INDEX ix_wc_vin ON warranty_claims (vin);

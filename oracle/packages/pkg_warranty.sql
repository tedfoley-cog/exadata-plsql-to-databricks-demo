CREATE OR REPLACE PACKAGE pkg_warranty AS
    c_labor_rate_try        CONSTANT NUMBER := 1850;   -- TRY per labour hour, all markets (Finance memo FIN-2025-07)
    c_pending_approval_rate CONSTANT NUMBER := 0.62;   -- trailing 24m approval ratio, reviewed yearly

    FUNCTION merge_claims(p_run_date DATE) RETURN NUMBER;
    PROCEDURE build_accrual(p_run_date DATE);
END pkg_warranty;
/
CREATE OR REPLACE PACKAGE BODY pkg_warranty AS
    FUNCTION merge_claims(p_run_date DATE) RETURN NUMBER IS
        l_rows NUMBER;
    BEGIN
        -- The dealer portal re-sends a claim every time its status changes; latest file wins.
        MERGE INTO warranty_claims t
        USING (SELECT *
                 FROM (SELECT s.*, ROW_NUMBER() OVER (PARTITION BY claim_ref ORDER BY load_ts DESC, src_file DESC) rn
                         FROM stg_warranty_claims s)
                WHERE rn = 1) s
           ON (t.claim_ref = s.claim_ref)
         WHEN MATCHED THEN UPDATE SET
              t.status         = s.status,
              t.labor_hrs      = s.labor_hrs,
              t.parts_cost     = s.parts_cost,
              t.currency       = s.currency,
              t.parts_cost_try = pkg_fx.to_try(s.parts_cost, s.currency, s.claim_date),
              t.labor_cost_try = ROUND(s.labor_hrs * c_labor_rate_try, 2),
              t.updated_at     = p_run_date
         WHEN NOT MATCHED THEN INSERT
              (claim_ref, vin, part_no, failure_date, claim_date, labor_hrs, parts_cost, currency, dealer_code, defect, status,
               parts_cost_try, labor_cost_try, created_at, updated_at)
         VALUES
              (s.claim_ref, s.vin, s.part_no, s.failure_date, s.claim_date, s.labor_hrs, s.parts_cost, s.currency, s.dealer_code,
               s.defect, s.status, pkg_fx.to_try(s.parts_cost, s.currency, s.claim_date), ROUND(s.labor_hrs * c_labor_rate_try, 2),
               p_run_date, p_run_date);
        l_rows := SQL%ROWCOUNT;
        RETURN l_rows;
    END merge_claims;

    PROCEDURE build_accrual(p_run_date DATE) IS
        l_period  DATE := TRUNC(p_run_date, 'MM');
        l_next    DATE := ADD_MONTHS(TRUNC(p_run_date, 'MM'), 1);
    BEGIN
        DELETE FROM warranty_accrual WHERE period_month = l_period;

        INSERT INTO warranty_accrual (period_month, model_code, claims_cnt, approved_cost_try, pending_cost_try, accrual_try,
                                      vehicles_in_warranty, claims_per_1000)
        WITH cl AS (
            SELECT v.model_code,
                   COUNT(*)                                                                           AS claims_cnt,
                   SUM(CASE WHEN wc.status = 'APPROVED' THEN wc.parts_cost_try + wc.labor_cost_try END) AS approved,
                   SUM(CASE WHEN wc.status = 'PENDING'  THEN wc.parts_cost_try + wc.labor_cost_try END) AS pending
              FROM warranty_claims wc
              JOIN vehicles v ON v.vin = wc.vin
             WHERE wc.claim_date >= l_period AND wc.claim_date < l_next
               AND wc.status <> 'REJECTED'
             GROUP BY v.model_code
        ),
        fleet AS (
            SELECT v.model_code, COUNT(*) AS in_warranty
              FROM vehicles v
              JOIN vehicle_models m ON m.model_code = v.model_code
             WHERE v.build_date < l_next
               AND ADD_MONTHS(v.build_date, m.warranty_months) > LAST_DAY(l_period)
             GROUP BY v.model_code
        )
        SELECT l_period, m.model_code,
               NVL(cl.claims_cnt, 0),
               NVL(cl.approved, 0),
               NVL(cl.pending, 0),
               NVL(cl.approved, 0) + ROUND(NVL(cl.pending, 0) * c_pending_approval_rate, 2),
               NVL(f.in_warranty, 0),
               ROUND(NVL(cl.claims_cnt, 0) * 1000 / NULLIF(f.in_warranty, 0), 2)
          FROM vehicle_models m
          LEFT JOIN cl    ON cl.model_code = m.model_code
          LEFT JOIN fleet f ON f.model_code = m.model_code;
    END build_accrual;
END pkg_warranty;
/

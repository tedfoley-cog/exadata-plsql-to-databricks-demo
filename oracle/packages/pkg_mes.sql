CREATE OR REPLACE PACKAGE pkg_mes AS
    -- Shift calendar (plant local time): A 06:00-13:59, B 14:00-21:59, C 22:00-05:59 (belongs to the day it started).
    c_day_start_hours CONSTANT NUMBER := 6;

    FUNCTION load_confirmations(p_run_id NUMBER) RETURN NUMBER;
    PROCEDURE build_shift_kpi(p_from_day DATE, p_to_day DATE);
END pkg_mes;
/
CREATE OR REPLACE PACKAGE BODY pkg_mes AS
    FUNCTION load_confirmations(p_run_id NUMBER) RETURN NUMBER IS
        l_rows NUMBER;
    BEGIN
        -- MES re-sends confirmations it is unsure were acknowledged: insert-only on CONF_ID, first copy wins.
        MERGE INTO prod_confirmations t
        USING (SELECT conf_id, order_id, work_center, conf_ts, good_qty, scrap_qty, scrap_reason
                 FROM (SELECT s.*, ROW_NUMBER() OVER (PARTITION BY conf_id ORDER BY load_ts, src_file) rn
                         FROM stg_prod_confirmations s)
                WHERE rn = 1) s
           ON (t.conf_id = s.conf_id)
         WHEN NOT MATCHED THEN
            INSERT (conf_id, order_id, work_center, conf_ts, good_qty, scrap_qty, scrap_reason, load_run_id)
            VALUES (s.conf_id, s.order_id, s.work_center, s.conf_ts, s.good_qty, s.scrap_qty, s.scrap_reason, p_run_id);
        l_rows := SQL%ROWCOUNT;
        RETURN l_rows;
    END load_confirmations;

    PROCEDURE build_shift_kpi(p_from_day DATE, p_to_day DATE) IS
    BEGIN
        DELETE FROM plant_shift_kpi WHERE prod_day BETWEEN TRUNC(p_from_day) AND TRUNC(p_to_day);

        INSERT INTO plant_shift_kpi (prod_day, plant_code, shift_code, orders_worked, good_qty, scrap_qty, scrap_rate_pct, top_scrap_reason)
        WITH c AS (
            SELECT TRUNC(pc.conf_ts - c_day_start_hours / 24)                         AS prod_day,
                   po.plant_code,
                   CASE WHEN TO_NUMBER(TO_CHAR(pc.conf_ts, 'HH24')) BETWEEN 6 AND 13 THEN 'A'
                        WHEN TO_NUMBER(TO_CHAR(pc.conf_ts, 'HH24')) BETWEEN 14 AND 21 THEN 'B'
                        ELSE 'C' END                                                   AS shift_code,
                   pc.order_id, pc.good_qty, pc.scrap_qty, pc.scrap_reason
              FROM prod_confirmations pc
              JOIN production_orders po ON po.order_id = pc.order_id
             WHERE pc.conf_ts >= TRUNC(p_from_day) + c_day_start_hours / 24
               AND pc.conf_ts <  TRUNC(p_to_day) + 1 + c_day_start_hours / 24
        ),
        r AS (
            SELECT prod_day, plant_code, shift_code, scrap_reason, SUM(scrap_qty) AS q
              FROM c
             WHERE scrap_reason IS NOT NULL
             GROUP BY prod_day, plant_code, shift_code, scrap_reason
        ),
        top AS (
            SELECT prod_day, plant_code, shift_code,
                   MAX(scrap_reason) KEEP (DENSE_RANK FIRST ORDER BY q DESC, scrap_reason) AS top_reason
              FROM r
             GROUP BY prod_day, plant_code, shift_code
        )
        SELECT c.prod_day, c.plant_code, c.shift_code,
               COUNT(DISTINCT c.order_id),
               SUM(c.good_qty),
               SUM(c.scrap_qty),
               ROUND(100 * SUM(c.scrap_qty) / NULLIF(SUM(c.good_qty) + SUM(c.scrap_qty), 0), 3),
               t.top_reason
          FROM c
          LEFT JOIN top t ON t.prod_day = c.prod_day AND t.plant_code = c.plant_code AND t.shift_code = c.shift_code
         GROUP BY c.prod_day, c.plant_code, c.shift_code, t.top_reason;
    END build_shift_kpi;
END pkg_mes;
/

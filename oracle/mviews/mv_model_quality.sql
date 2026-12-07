-- Feeds the Quality Council report (OBIEE). Complete refresh at the end of the daily close.
CREATE MATERIALIZED VIEW mv_model_quality
BUILD IMMEDIATE
REFRESH COMPLETE ON DEMAND
AS
SELECT model_code,
       TRUNC(claim_date, 'MM')               AS claim_month,
       defect_code,
       COUNT(*)                              AS claims,
       SUM(CASE WHEN status = 'APPROVED' THEN total_cost_try ELSE 0 END) AS approved_cost_try,
       ROUND(AVG(months_in_service), 2)      AS avg_months_in_service,
       ROUND(MEDIAN(months_in_service), 1)   AS median_months_in_service
  FROM v_warranty_claim_detail
 WHERE status <> 'REJECTED'
 GROUP BY model_code, TRUNC(claim_date, 'MM'), defect_code;

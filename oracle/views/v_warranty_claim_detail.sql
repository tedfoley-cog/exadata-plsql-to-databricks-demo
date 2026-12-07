CREATE OR REPLACE VIEW v_warranty_claim_detail AS
SELECT wc.claim_ref,
       wc.vin,
       v.model_code,
       m.model_name,
       v.plant_code,
       v.build_date,
       wc.part_no,
       p.description                                    AS part_description,
       p.supplier_id,
       wc.failure_date,
       wc.claim_date,
       ROUND(MONTHS_BETWEEN(wc.failure_date, v.build_date), 1) AS months_in_service,
       wc.dealer_code,
       d.country                                        AS dealer_country,
       SUBSTR(wc.defect, 1, INSTR(wc.defect, ' ') - 1)  AS defect_code,
       wc.status,
       wc.parts_cost_try + wc.labor_cost_try            AS total_cost_try
  FROM warranty_claims wc
  JOIN vehicles v        ON v.vin = wc.vin
  JOIN vehicle_models m  ON m.model_code = v.model_code
  JOIN parts p           ON p.part_no = wc.part_no
  LEFT JOIN dealers d    ON d.dealer_code = wc.dealer_code;

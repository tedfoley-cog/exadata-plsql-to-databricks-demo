CREATE OR REPLACE PACKAGE pkg_dealer_extract AS
    -- Legacy: weekly claim statement files for the dealer SFTP. The SFTP was decommissioned in 2025 (dealers use the portal);
    -- the job is still defined but DISABLED.
    c_dir CONSTANT VARCHAR2(30) := 'KCV_OUT';
    PROCEDURE write_statements(p_week_start DATE);
END pkg_dealer_extract;
/
CREATE OR REPLACE PACKAGE BODY pkg_dealer_extract AS
    PROCEDURE write_statements(p_week_start DATE) IS
        f UTL_FILE.FILE_TYPE;
    BEGIN
        FOR d IN (SELECT DISTINCT dealer_code FROM warranty_claims
                   WHERE claim_date >= p_week_start AND claim_date < p_week_start + 7 AND dealer_code IS NOT NULL) LOOP
            f := UTL_FILE.FOPEN(c_dir, 'STMT_' || d.dealer_code || '_' || TO_CHAR(p_week_start, 'YYYYMMDD') || '.txt', 'w');
            FOR c IN (SELECT claim_ref, status, parts_cost_try + labor_cost_try AS total_try FROM warranty_claims
                       WHERE dealer_code = d.dealer_code AND claim_date >= p_week_start AND claim_date < p_week_start + 7
                       ORDER BY claim_ref) LOOP
                UTL_FILE.PUT_LINE(f, RPAD(c.claim_ref, 12) || RPAD(c.status, 10) || LPAD(TO_CHAR(c.total_try, 'FM999999990.00'), 14));
            END LOOP;
            UTL_FILE.FCLOSE(f);
        END LOOP;
    EXCEPTION
        WHEN OTHERS THEN
            IF UTL_FILE.IS_OPEN(f) THEN UTL_FILE.FCLOSE(f); END IF;
            RAISE;
    END write_statements;
END pkg_dealer_extract;
/

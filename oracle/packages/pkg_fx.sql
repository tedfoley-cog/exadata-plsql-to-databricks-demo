CREATE OR REPLACE PACKAGE pkg_fx AS
    -- Treasury publishes rates on TCMB business days only. Weekends/holidays use the last rate ON OR BEFORE the date.
    FUNCTION rate_to_try(p_ccy VARCHAR2, p_date DATE) RETURN NUMBER RESULT_CACHE;
    FUNCTION to_try(p_amount NUMBER, p_ccy VARCHAR2, p_date DATE) RETURN NUMBER;
END pkg_fx;
/
CREATE OR REPLACE PACKAGE BODY pkg_fx AS
    FUNCTION rate_to_try(p_ccy VARCHAR2, p_date DATE) RETURN NUMBER RESULT_CACHE IS
        l_rate fx_rates.rate%TYPE;
    BEGIN
        IF p_ccy = 'TRY' THEN
            RETURN 1;
        END IF;
        SELECT MAX(rate) KEEP (DENSE_RANK LAST ORDER BY rate_date)
          INTO l_rate
          FROM fx_rates
         WHERE from_ccy = p_ccy AND to_ccy = 'TRY' AND rate_date <= TRUNC(p_date);
        IF l_rate IS NULL THEN
            RAISE_APPLICATION_ERROR(-20010, 'No FX rate ' || p_ccy || '->TRY on or before ' || TO_CHAR(p_date, 'YYYY-MM-DD'));
        END IF;
        RETURN l_rate;
    END rate_to_try;

    FUNCTION to_try(p_amount NUMBER, p_ccy VARCHAR2, p_date DATE) RETURN NUMBER IS
    BEGIN
        RETURN ROUND(p_amount * rate_to_try(p_ccy, p_date), 2);
    END to_try;
END pkg_fx;
/

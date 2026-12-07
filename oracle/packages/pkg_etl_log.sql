CREATE OR REPLACE PACKAGE pkg_etl_log AS
    -- Step-level run log for the nightly close. Autonomous so a failed step's log survives the rollback.
    FUNCTION start_step(p_job VARCHAR2, p_step VARCHAR2, p_run_date DATE) RETURN NUMBER;
    PROCEDURE end_step(p_run_id NUMBER, p_status VARCHAR2, p_rows NUMBER DEFAULT NULL, p_message VARCHAR2 DEFAULT NULL);
END pkg_etl_log;
/
CREATE OR REPLACE PACKAGE BODY pkg_etl_log AS
    FUNCTION start_step(p_job VARCHAR2, p_step VARCHAR2, p_run_date DATE) RETURN NUMBER IS
        PRAGMA AUTONOMOUS_TRANSACTION;
        l_id etl_run_log.run_id%TYPE;
    BEGIN
        INSERT INTO etl_run_log (run_id, job_name, step_name, run_date, started_at, status)
        VALUES (seq_etl_run.NEXTVAL, p_job, p_step, p_run_date, SYSTIMESTAMP, 'RUNNING')
        RETURNING run_id INTO l_id;
        COMMIT;
        RETURN l_id;
    END start_step;

    PROCEDURE end_step(p_run_id NUMBER, p_status VARCHAR2, p_rows NUMBER DEFAULT NULL, p_message VARCHAR2 DEFAULT NULL) IS
        PRAGMA AUTONOMOUS_TRANSACTION;
    BEGIN
        UPDATE etl_run_log
           SET ended_at = SYSTIMESTAMP, status = p_status, rows_affected = p_rows, message = SUBSTR(p_message, 1, 4000)
         WHERE run_id = p_run_id;
        COMMIT;
    END end_step;
END pkg_etl_log;
/

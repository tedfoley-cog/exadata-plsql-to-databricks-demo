CREATE OR REPLACE PACKAGE pkg_daily_close AS
    -- Nightly close, kicked off by job KCV_DAILY_CLOSE at 06:30 Europe/Istanbul after wf_KCV_DAILY_LOAD lands staging.
    c_job CONSTANT VARCHAR2(30) := 'KCV_DAILY_CLOSE';
    PROCEDURE run(p_run_date DATE DEFAULT TRUNC(SYSDATE));
END pkg_daily_close;
/
CREATE OR REPLACE PACKAGE BODY pkg_daily_close AS
    PROCEDURE run(p_run_date DATE DEFAULT TRUNC(SYSDATE)) IS
        l_run  NUMBER;
        l_rows NUMBER;
        l_step VARCHAR2(60);
    BEGIN
        l_step := 'MES_CONFIRMATIONS';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        l_rows := pkg_mes.load_confirmations(l_run);
        pkg_etl_log.end_step(l_run, 'OK', l_rows);

        l_step := 'WARRANTY_MERGE';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        l_rows := pkg_warranty.merge_claims(p_run_date);
        pkg_etl_log.end_step(l_run, 'OK', l_rows);

        -- re-close yesterday too: MES delivers late confirmations for the previous C shift
        l_step := 'SHIFT_KPI';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        pkg_mes.build_shift_kpi(p_run_date - 2, p_run_date - 1);
        pkg_etl_log.end_step(l_run, 'OK', SQL%ROWCOUNT);

        l_step := 'WARRANTY_ACCRUAL';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        pkg_warranty.build_accrual(p_run_date);
        pkg_etl_log.end_step(l_run, 'OK', SQL%ROWCOUNT);

        l_step := 'MRP_EXPLOSION';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        pkg_mrp.explode_requirements(p_run_date);
        pkg_etl_log.end_step(l_run, 'OK', SQL%ROWCOUNT);

        COMMIT;

        l_step := 'MV_REFRESH';
        l_run  := pkg_etl_log.start_step(c_job, l_step, p_run_date);
        DBMS_MVIEW.REFRESH('MV_MODEL_QUALITY', method => 'C', atomic_refresh => FALSE);
        pkg_etl_log.end_step(l_run, 'OK');
    EXCEPTION
        WHEN OTHERS THEN
            ROLLBACK;
            pkg_etl_log.end_step(l_run, 'FAILED', NULL, l_step || ': ' || SQLERRM || CHR(10) || DBMS_UTILITY.FORMAT_ERROR_BACKTRACE);
            RAISE;
    END run;
END pkg_daily_close;
/

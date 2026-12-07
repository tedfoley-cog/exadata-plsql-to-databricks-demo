-- Exported from DBA_SCHEDULER_JOBS (owner KCV, production). tools/oracle_golden.py disables every job after creating it,
-- so nothing fires on its own in the demo container.
BEGIN
    DBMS_SCHEDULER.CREATE_JOB(
        job_name        => 'KCV_DAILY_CLOSE',
        job_type        => 'PLSQL_BLOCK',
        job_action      => 'BEGIN pkg_daily_close.run(TRUNC(SYSDATE)); END;',
        start_date      => TO_TIMESTAMP_TZ('2021-03-01 06:30:00 Europe/Istanbul', 'YYYY-MM-DD HH24:MI:SS TZR'),
        repeat_interval => 'FREQ=DAILY;BYHOUR=6;BYMINUTE=30;BYSECOND=0',
        enabled         => TRUE,
        comments        => 'Nightly close: MES + warranty merge, shift KPI, warranty accrual, MRP, MV refresh. Waits for wf_KCV_DAILY_LOAD.');
    DBMS_SCHEDULER.CREATE_JOB(
        job_name        => 'KCV_DEALER_STATEMENTS',
        job_type        => 'PLSQL_BLOCK',
        job_action      => 'BEGIN pkg_dealer_extract.write_statements(TRUNC(SYSDATE, ''IW'') - 7); END;',
        start_date      => TO_TIMESTAMP_TZ('2019-06-03 05:00:00 Europe/Istanbul', 'YYYY-MM-DD HH24:MI:SS TZR'),
        repeat_interval => 'FREQ=WEEKLY;BYDAY=MON;BYHOUR=5',
        enabled         => FALSE,
        comments        => 'DISABLED 2025-04: dealer SFTP decommissioned.');
    DBMS_SCHEDULER.CREATE_JOB(
        job_name        => 'KCV_PURGE_RUN_LOG',
        job_type        => 'PLSQL_BLOCK',
        job_action      => 'BEGIN DELETE FROM etl_run_log WHERE started_at < SYSTIMESTAMP - INTERVAL ''400'' DAY; COMMIT; END;',
        repeat_interval => 'FREQ=MONTHLY;BYMONTHDAY=1;BYHOUR=2',
        enabled         => TRUE);
END;
/

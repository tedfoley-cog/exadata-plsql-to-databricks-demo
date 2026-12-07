# Lakeflow Jobs (day zero: empty)

`kcv_daily_close.job.yml` goes here once the nightly schedule is migrated. It replaces the DBMS_SCHEDULER job
`KCV_DAILY_CLOSE` and the PowerCenter workflow `wf_KCV_DAILY_LOAD` (file-arrival trigger on the landing volume
instead of a 05:30 / 06:30 timer pair). `KCV_DEALER_STATEMENTS` and `KCV_PURGE_RUN_LOG` are not migrated.

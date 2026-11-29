# DEGRADED — verified 2026-11-29 (UTC timestamps)

The accepted deployment has NOT been repaired/recreated by this task. Keep DEGRADED.

Read-only observations: PostgreSQL contains five unpublished events. The latest order's four events (sequences 77–80) have attempts=0, no publication timestamp/key/error. The persisted Airflow metadata has foody_cloud_incremental paused=1, active=1; scheduler heartbeat was fresh. Environment enable flags do not override a persisted DAG pause. Publishing runs inside this DAG, not an independent always-on publisher. Thus these events have never reached the publisher, rather than demonstrating an AWS denial.

Why paused: UNKNOWN. A paused flag proves state, not actor or intent. No evidence established maintenance, startup defaults or operator attribution. Do not invent a cause.

Last successful quality gate: 2026-11-28T13:52:34.245394Z. Export/load callbacks belong to the Nov29 run, while dbt/quality callbacks belong to Nov28. A successful old gate cannot certify the newer unfinished run. RAW load marker is absent. Read-only Airflow HTTP health from the backend at this investigation returned connection refused, independently of the fresh scheduler metadata heartbeat. Do not conflate HTTP webserver health, scheduler liveness, DAG pause, task completion and warehouse freshness.

Latest stale run scheduled__2026-11-29T09:08:00+00:00 remains RUNNING: Sales publish/load SUCCESS, dbt_sales_refresh SCHEDULED; review publisher UP_FOR_RETRY; downstream tasks not completed. No task state was changed and no DAG was unpaused.

Source correction: src/monitoring/system_status.py aggregates essential services, actual queue, read-only Airflow metadata and durable cloud callbacks. Missing telemetry stays UNKNOWN/DEGRADED. API /system-status supplies the System Health card; Prometheus scrape health is displayed separately. New metric gauges expose backlog age, pause, heartbeat age, gate age and callback/batch observations. Callback time is explicitly not business-data freshness. Query failure no longer leaves a stale queue gauge advertised as current.

LIMITATION: image-resident source is not deployed. Active Grafana provisioning/DAG bind mounts were left semantically unchanged. A proposed DAG guard was withdrawn after its live bind mount was identified. No pipeline recovery claim is made.

Additional confirmed health-probe defect: Docker healthcheck in review-only mode runs `airflow jobs check --job-type SchedulerJob --local`, and the container command runs ONLY `airflow scheduler`. No webserver is intended in that mode. Backend currently has FOODY_AIRFLOW_MONITOR_ENABLED=true but no corresponding mode flag, so its HTTP probe incorrectly reports Airflow DOWN. Source fix: docker-compose.airflow.yml forwards FOODY_AIRFLOW_SCHEDULER_ONLY from the same FOODY_PUBLIC_REVIEW_AUTO_SYNC selector to backend/BI. operations.health_summary then checks read-only scheduler heartbeat (fresh<120s / stale DOWN / unavailable UNKNOWN). HTTP checks are retained for full standalone mode. New tests prove no false HTTP dependency. The paused DAG still degrades aggregate sync status even with a healthy scheduler. No actual webserver restart is necessary for this mode, and no Compose deployment was executed.

Final read-only snapshot: orders=405443, outbox total=78, pending=5, oldest09:18:13.035302Z. Persisted DAG paused=1/active=1; old Nov29T09:08 run still running; fresh scheduler heartbeat14:29:41.784893UTC. Accepted Docker services remain running. Real recovery remains pending authorization.

"""Read-only aggregate health. Scheduler liveness is not pipeline freshness."""

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def _time(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def airflow_snapshot(path=None, now=None):
    """Never initialize/modify metadata; absent/locked metadata stays UNKNOWN."""
    result = {"state": "UNKNOWN", "paused": None, "heartbeat_age_seconds": None}
    path = Path(path or os.getenv("FOODY_AIRFLOW_METADATA_PATH", "state/airflow/airflow.db"))
    if not path.is_file() or path.is_symlink():
        return result
    try:
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2) as db:
            db.execute("PRAGMA query_only=ON")
            paused = db.execute(
                "SELECT is_paused FROM dag WHERE dag_id=? AND is_active=1",
                ("foody_cloud_incremental",),
            ).fetchone()
            job = db.execute(
                "SELECT latest_heartbeat FROM job WHERE job_type='SchedulerJob' "
                "AND state='running' ORDER BY latest_heartbeat DESC LIMIT 1"
            ).fetchone()
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if {"dag_run", "task_instance"} <= tables:
                unfinished = db.execute(
                    "SELECT run_id,start_date FROM dag_run WHERE dag_id=? AND state='running' ORDER BY start_date DESC LIMIT 1",
                    ("foody_cloud_incremental",),
                ).fetchone()
                if unfinished:
                    active = db.execute(
                        "SELECT count(*) FROM task_instance WHERE dag_id=? AND run_id=? AND state IN ('running','queued','restarting')",
                        ("foody_cloud_incremental", unfinished[0]),
                    ).fetchone()[0]
                    run_age = (
                        max(0, ((now or datetime.now(UTC)) - _time(unfinished[1])).total_seconds())
                        if unfinished[1]
                        else None
                    )
                    result.update(
                        unfinished_run_age_seconds=run_age,
                        active_task_instances=active,
                        unfinished_run="POTENTIALLY_STALE"
                        if run_age is not None and run_age > 900 and active == 0
                        else "RUNNING_METADATA",
                    )
        age = (
            max(0, ((now or datetime.now(UTC)) - _time(job[0])).total_seconds())
            if job and job[0]
            else None
        )
        result.update(paused=bool(paused[0]) if paused else None, heartbeat_age_seconds=age)
        result["state"] = (
            "PAUSED"
            if result["paused"]
            else "RUNNING"
            if paused and age is not None and age < 120
            else "UNKNOWN"
        )
        if age is not None and age >= 120:
            result["state"] = "SCHEDULER_STALE"
    except (OSError, sqlite3.Error, ValueError, TypeError):
        pass
    return result


def aggregate(services, outbox, cloud, airflow):
    """Public-safe reasons, without hostnames, SQL, credentials or user data."""
    reasons = []
    core = ("backend", "postgres", "ordering-web")
    down = any(services.get(name) == "DOWN" for name in core)
    if down:
        reasons.append("Dịch vụ đặt món thiết yếu chưa sẵn sàng.")
    if any(services.get(name) != "HEALTHY" for name in core) and not down:
        reasons.append("Chưa xác minh đầy đủ sức khỏe dịch vụ thiết yếu.")
    pending = outbox.get("pending")
    if pending is None:
        reasons.append("Chưa đọc được hàng đợi đồng bộ.")
    elif pending:
        reasons.append("Có sự kiện đã lưu đang chờ đồng bộ.")
    enabled = cloud.get("status") != "DISABLED"
    if enabled:
        if services.get("airflow") == "DOWN":
            reasons.append("Endpoint sức khỏe Airflow chưa sẵn sàng.")
        if airflow.get("paused") is True:
            reasons.insert(
                0,
                "DAG đồng bộ đang tạm dừng; scheduler hoạt động không đồng nghĩa dữ liệu đã đồng bộ.",
            )
        if airflow.get("heartbeat_age_seconds") is None or airflow["heartbeat_age_seconds"] >= 120:
            reasons.append("Nhịp scheduler chưa được xác minh hoặc đã cũ.")
        if airflow.get("paused") is None:
            reasons.append("Chưa xác minh trạng thái DAG.")
        if airflow.get("unfinished_run") == "POTENTIALLY_STALE":
            reasons.append(
                "Có lượt đồng bộ chưa kết thúc cần người vận hành kiểm tra; chưa tự xác nhận đã bỏ dở."
            )
        if cloud.get("status") != "HEALTHY":
            reasons.append("Chuỗi đồng bộ chưa có kiểm tra hoàn tất mới và nhất quán.")
        if not cloud.get("raw_loaded_at"):
            reasons.append("Chưa có mốc tải dữ liệu RAW được xác minh.")
    return {
        "status": "DOWN" if down else "DEGRADED" if reasons else "HEALTHY",
        "primary_reason": reasons[0] if reasons else "Các kiểm tra bắt buộc đã đạt.",
        "reasons": reasons,
        "pending_outbox": pending,
        "oldest_pending_utc": outbox.get("oldest_pending_utc"),
        "last_successful_sync_utc": cloud.get("last_success_utc"),
        "airflow": airflow,
        "cloud_status": cloud.get("status", "UNKNOWN"),
        # Callback time is not the freshness of warehouse business rows.
        "raw_data_loaded_at": cloud.get("raw_loaded_at"),
        "data_freshness": "OBSERVED_LOAD" if cloud.get("raw_loaded_at") else "UNKNOWN",
        "observed_at_utc": datetime.now(UTC).isoformat(),
    }


def snapshot():
    from src.monitoring.cloud_pipeline import cloud_snapshot
    from src.monitoring.operations import health_summary, outbox_snapshot

    return aggregate(health_summary(), outbox_snapshot(), cloud_snapshot(), airflow_snapshot())

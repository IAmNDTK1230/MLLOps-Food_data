"""Read-only local runtime audit. Run from the existing project, never print secrets."""

import json
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import requests

from scripts.configure_ai_readonly import read


def main():
    session = requests.Session()
    session.trust_env = False
    result = {"observed_at_utc": datetime.now(UTC).isoformat()}
    urls = {
        "Qwen": "http://localhost:8193/health",
        "backend": "http://localhost:8000/health",
        "Business Intelligence": "http://localhost:8501/_stcore/health",
        "Ordering Web": "http://localhost:8502/_stcore/health",
        "Prometheus": "http://localhost:9090/-/healthy",
        "Grafana": "http://localhost:3000/api/health",
        "Airflow": "http://localhost:8088/health",
    }
    for name, url in urls.items():
        try:
            r = session.get(url, timeout=5)
            result[name] = {
                "http_status": r.status_code,
                "status": "PASS" if r.status_code == 200 else "FAIL",
            }
            if name == "Airflow":
                result[name]["components"] = {
                    k: v.get("status") for k, v in r.json().items() if isinstance(v, dict)
                }
        except Exception as error:
            result[name] = {"status": "FAIL", "error_category": type(error).__name__}
    env = read(Path(".env.demo"))
    with psycopg.connect(
        host="127.0.0.1",
        connect_timeout=5,
        port=env.get("FOODY_POSTGRES_PORT", 5433),
        user="foody",
        password=env["FOODY_DB_PASSWORD"],
        dbname="foody",
    ) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        result["PostgreSQL"] = {
            "status": "PASS",
            "select_1": conn.execute("SELECT 1").fetchone()[0],
        }
    targets = session.get("http://localhost:9090/api/v1/targets", timeout=5).json()["data"][
        "activeTargets"
    ]
    result["prometheus_targets"] = [
        {"job": t["labels"]["job"], "health": t["health"], "last_error": t["lastError"]}
        for t in targets
    ]
    queries = [
        "sum(cross_analysis_requests_total)",
        "sum(text_to_sql_requests_total)",
        "foody_online_event_pending",
        "foody_cloud_stage_success",
    ]
    result["metric_queries"] = {
        q: session.get("http://localhost:9090/api/v1/query", params={"query": q}, timeout=5).json()[
            "data"
        ]["result"]
        for q in queries
    }
    auth = ("admin", env["FOODY_GRAFANA_PASSWORD"])
    dashboard = session.get(
        "http://localhost:3000/api/dashboards/uid/foody-review2", auth=auth, timeout=5
    )
    result["grafana_dashboard"] = {
        "http_status": dashboard.status_code,
        "panels": len(dashboard.json().get("dashboard", {}).get("panels", [])),
    }
    proxy = session.get(
        "http://localhost:3000/api/datasources/proxy/uid/foody-prometheus/api/v1/query",
        params={"query": "up"},
        auth=auth,
        timeout=5,
    )
    result["grafana_datasource_query"] = {
        "http_status": proxy.status_code,
        "series": len(proxy.json().get("data", {}).get("result", [])),
    }
    Path("reports/implementation/service_health.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(json.dumps({k: v for k, v in result.items() if k != "metric_queries"}, indent=2))


if __name__ == "__main__":
    main()

"""Limited extracted-path smoke. Never start Qwen/PhoBERT or accepted resources."""

import json
import os
import secrets
import subprocess
import time

import psycopg
import requests

from scripts.build_portable_release import ROOT, write

EXTRACT = ROOT / "dist/Portable Smoke Test/Foody_Intelligence_Portable_Demo"
OUT = ROOT / "reports/portable_release"


def main():
    assert EXTRACT.is_dir() and " " in str(EXTRACT)
    path = EXTRACT / ".env.portable"
    if path.exists():
        cfg = dict(
            line.split("=", 1)
            for line in path.read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
    else:
        cfg = dict(
            line.split("=", 1)
            for line in (EXTRACT / ".env.example").read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
        cfg.update(
            COMPOSE_PROJECT_NAME="foody-portable-extraction-test",
            PORTABLE_PG_PORT="15433",
            PORTABLE_API_PORT="18000",
            PORTABLE_QWEN_PORT="18193",
            PORTABLE_BI_PORT="18501",
            PORTABLE_ORDERING_PORT="18502",
            PORTABLE_AIRFLOW_PORT="18088",
            PORTABLE_PROM_PORT="19090",
            PORTABLE_GRAFANA_PORT="13000",
        )
        for k in [
            "PORTABLE_DB_PASSWORD",
            "PORTABLE_AI_PASSWORD",
            "PORTABLE_GRAFANA_PASSWORD",
            "PORTABLE_AIRFLOW_PASSWORD",
        ]:
            cfg[k] = secrets.token_hex(24)
        path.write_text("\n".join(k + "=" + v for k, v in cfg.items()) + "\n", encoding="utf-8")
    assert (
        cfg["COMPOSE_PROJECT_NAME"] == "foody-portable-extraction-test"
        and cfg["PORTABLE_MODE"] == "local"
        and cfg["PORTABLE_CLOUD_WRITES"] == "false"
    )
    assert (
        not (EXTRACT / "models/phobert_absa/absa.pt").exists()
        and not (EXTRACT / "models/phobert_absa/relevance.joblib").exists()
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("AWS_", "SNOWFLAKE_", "FOODY_", "PORTABLE_", "COMPOSE_"))
    }
    env.update(cfg)
    base = [
        "docker",
        "compose",
        "--project-name",
        cfg["COMPOSE_PROJECT_NAME"],
        "--env-file",
        str(path),
        "-f",
        str(EXTRACT / "docker-compose.portable.yml"),
    ]

    def compose(*args, capture=False, check=True):
        r = subprocess.run(base + list(args), cwd=EXTRACT, env=env, capture_output=True, text=True)
        if r.returncode and check:
            raise RuntimeError("isolated compose failed; exit=" + str(r.returncode))
        return r

    session = requests.Session()
    session.trust_env = False

    def wait(fn, seconds=240):
        until = time.monotonic() + seconds
        while True:
            try:
                return fn()
            except Exception:
                if time.monotonic() > until:
                    raise
                time.sleep(2)

    def get(port, path):
        r = session.get("http://127.0.0.1:" + str(port) + path, timeout=10)
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            return r.text

    def api(method, path, body=None):
        r = session.request(method, "http://127.0.0.1:18000" + path, json=body, timeout=90)
        r.raise_for_status()
        return r.json()

    def connect():
        return psycopg.connect(
            host="127.0.0.1",
            port=15433,
            user="foody",
            password=cfg["PORTABLE_DB_PASSWORD"],
            dbname="foody",
            connect_timeout=3,
        )

    def counts():
        with connect() as c:
            c.execute("SET TRANSACTION READ ONLY")
            return list(
                c.execute(
                    "SELECT (SELECT COUNT(*) FROM fact_order),(SELECT COUNT(*) FROM fact_review_v2),(SELECT COUNT(*) FROM fact_review_aspect),(SELECT COUNT(*) FROM portable_bootstrap_state)"
                ).fetchone()
            )

    # Free only the preparation test's port; preserve its volume and every
    # accepted container. This is not the accepted PostgreSQL instance.
    subprocess.run(
        ["docker", "stop", "foody-portable-release-test-postgres-1"],
        check=True,
        capture_output=True,
    )
    compose("up", "-d", "--no-build", "postgres", "data-init")
    baseline = wait(counts)
    assert baseline == [405412, 20865, 60267, 1]
    with connect() as c:
        c.execute("SET TRANSACTION READ ONLY")
        exclusions = c.execute("SELECT COUNT(*) FROM portable_rag_exclusions").fetchone()[0]
        assert exclusions == 40
        ai_role = c.execute(
            "SELECT has_table_privilege('foody_ai_readonly','public.fact_order','UPDATE'),has_table_privilege('foody_ai_readonly','public.fact_review_v2','DELETE')"
        ).fetchone()
        assert ai_role == (False, False)
    # Deliberately omit Qwen and Airflow: second-model/full-stack tests are SKIPPED.
    services = ["rag-backend", "streamlit", "ordering-web", "prometheus", "grafana"]
    compose("up", "-d", "--no-build", "--no-deps", *services)
    http_checks = {}
    for name, port, path in [
        ("backend", 18000, "/health"),
        ("bi", 18501, "/_stcore/health"),
        ("ordering", 18502, "/_stcore/health"),
        ("prometheus", 19090, "/-/healthy"),
        ("grafana", 13000, "/api/health"),
    ]:
        wait(lambda p=port, u=path: get(p, u))
        http_checks[name] = "PASS"
    restaurants = api("GET", "/ordering/restaurants")
    assert len(restaurants) == 3
    menu = api("GET", "/ordering/restaurants/145/menu")
    variant = next(
        v
        for item in menu
        if item.get("is_available", True)
        for v in item["variants"]
        if float(v["unit_price"]) > 0
    )
    # These two API cases execute verified parameterized SQL only. They do not
    # invoke an LLM, embedding or PhoBERT model and are not full AI acceptance.
    sale = api(
        "POST",
        "/sales-ai",
        {"restaurant_id": "145", "question": "Tổng doanh thu của toàn bộ hệ thống là bao nhiêu?"},
    )
    with connect() as c:
        c.execute("SET TRANSACTION READ ONLY")
        expected = c.execute(
            "SELECT SUM(COALESCE(total_amount,sales_amount)) FROM fact_order WHERE UPPER(order_status)='DELIVERED'"
        ).fetchone()[0]
    actual = sale["sql_facts"][0]["delivered_revenue"]
    assert (
        float(actual) == float(expected) and sale["execution_mode"] == "VERIFIED_ANALYTICS_FALLBACK"
    )
    cross = api(
        "POST",
        "/cross-analysis",
        {
            "restaurant_id": "145",
            "question": "Khách hàng thường chê chất lượng món ăn hay thái độ phục vụ nhiều hơn?",
            "start_date": "2025-01-01",
            "end_date": "2026-11-23",
        },
    )
    metrics = cross["analysis"]["supporting_metrics"][0]
    assert (
        metrics["food_complaints"] == 44
        and metrics["service_complaints"] == 29
        and cross["sql_details"]["generated"] is False
    )
    progress = OUT / "isolated_smoke_progress.json"
    if progress.exists():
        order_id = json.loads(progress.read_text())["order_id"]
    else:
        order = api(
            "POST",
            "/ordering/orders",
            {
                "restaurant_id": "145",
                "lines": [{"variant_id": variant["variant_id"], "quantity": 1}],
            },
        )
        assert order["status"] == "PENDING"
        order_id = order["order_id"]
        write(progress, {"order_id": order_id})
    with connect() as c:
        status = c.execute(
            "SELECT order_status FROM fact_order WHERE order_id=%s", (order_id,)
        ).fetchone()[0]
    if status == "PENDING":
        assert api("POST", "/ordering/orders/" + order_id + "/cancel", {})["status"] == "CANCELLED"
    after = counts()
    assert after == [405413, 20865, 60267, 1]

    def monitoring():
        targets = get(19090, "/api/v1/targets")["data"]["activeTargets"]
        assert len(targets) == 2 and all(t["health"] == "up" for t in targets)
        real = get(19090, "/api/v1/query?query=up")
        assert real["status"] == "success" and len(real["data"]["result"]) == 2
        r = session.get(
            "http://127.0.0.1:13000/api/datasources/uid/foody-prometheus/health",
            auth=("admin", cfg["PORTABLE_GRAFANA_PASSWORD"]),
            timeout=10,
        )
        r.raise_for_status()
        assert r.json()["status"] == "OK"
        return {"targets_up": len(targets), "real_up_query": "PASS", "grafana_datasource": "OK"}

    mon = wait(monitoring)
    full_health = compose(
        "exec", "-T", "rag-backend", "python", "-m", "src.portable.control", "health", check=False
    )
    health = json.loads(full_health.stdout)
    assert (
        full_health.returncode != 0
        and health["status"] == "FAIL"
        and health["checks"]["cloud"]["status"] == "DISABLED"
    )
    assert (
        health["checks"]["models"]["status"] == "FAIL"
        and health["checks"]["qwen"]["status"] == "FAIL"
    )
    data_init = compose("run", "--rm", "--no-deps", "-T", "data-init")
    assert "REUSED" in data_init.stdout and counts() == after
    compose("stop", "--timeout", "30")
    compose("up", "-d", "--no-build", "--no-deps", "postgres", *services)
    wait(lambda: get(18000, "/health"))
    assert wait(counts) == after
    result = {
        "status": "PASS",
        "project": cfg["COMPOSE_PROJECT_NAME"],
        "path_contains_spaces": True,
        "fresh_seed_counts": baseline,
        "after_isolated_order_counts": after,
        "isolated_order_id": order_id,
        "http": http_checks,
        "ordering_menu_create_cancel": "PASS",
        "sql_only_sales_smoke": "PASS",
        "sql_only_cross_smoke": "PASS",
        "full_ai_executed": False,
        "second_model_server_started": False,
        "private_models_installed": False,
        "cloud_writes": False,
        "monitoring": mon,
        "full_health_refuses_false_green": "PASS",
        "data_init_idempotency": "PASS",
        "stop_start_persistence": "PASS",
        "cloud_credentials_used": False,
        "accepted_resources_reconfigured": False,
    }
    write(OUT / "isolated_smoke.json", result)
    compose("stop", "--timeout", "30")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

"""Verify live Prometheus samples and Grafana query frames after acceptance."""

import base64
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def get(url, headers=None, data=None):
    request = urllib.request.Request(url, headers=headers or {}, data=data)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


PROMETHEUS = os.getenv("FOODY_ACCEPTANCE_PROMETHEUS_URL", "http://localhost:9090").rstrip("/")
GRAFANA = os.getenv("FOODY_ACCEPTANCE_GRAFANA_URL", "http://localhost:3000").rstrip("/")


def prom(expr):
    result = get(PROMETHEUS + "/api/v1/query?query=" + urllib.parse.quote(expr))["data"]["result"]
    if not result:
        return None
    value = float(result[0]["value"][1])
    return value if math.isfinite(value) else None


def main():
    root = Path("reports/cross_chat")
    acceptance = json.loads((root / "live_acceptance_summary.json").read_text(encoding="utf-8"))
    cases = acceptance["results"]
    assert len(cases) == 8
    expected = {
        "cross_analysis_requests_total": 8,
        "cross_analysis_qwen_generated_total": acceptance["qwen_generated"],
        "cross_analysis_fallback_total": acceptance["grounded_fallback"],
        "cross_analysis_validation_failure_total": sum(
            a["status"] == "REJECTED" for c in cases for a in c["validation"]["attempts"]
        ),
        "cross_analysis_duration_seconds_count": 8,
    }
    actual = {}
    for _ in range(15):
        actual = {name: prom("sum(" + name + ")") for name in expected}
        if actual == expected:
            break
        time.sleep(2)
    targets = get(PROMETHEUS + "/api/v1/targets")["data"]["activeTargets"]
    targets = [
        {
            "job": t["labels"]["job"],
            "health": t["health"],
            "lastError": t.get("lastError", ""),
            "scrapeUrl": t["scrapeUrl"],
        }
        for t in targets
        if t["labels"].get("job") in {"foody-api", "foody-streamlit"}
    ]
    settings = dict(
        line.split("=", 1)
        for line in Path(".env.demo").read_text(encoding="utf-8-sig").splitlines()
        if "=" in line and not line.startswith("#")
    )
    password = settings.get("FOODY_GRAFANA_PASSWORD") or settings.get("GRAFANA_ADMIN_PASSWORD")
    assert password, "Grafana password configuration absent"
    headers = {
        "Authorization": "Basic " + base64.b64encode(("admin:" + password).encode()).decode(),
        "Content-Type": "application/json",
    }
    dashboard = get(GRAFANA + "/api/dashboards/uid/foody-review2", headers)["dashboard"]
    wanted = [
        "Cross Analysis Requests",
        "Qwen Generated Answers",
        "Cross Analysis Fallback Rate",
        "P95 Cross Analysis Latency",
    ]
    panels = []
    queries = []
    for index, title in enumerate(wanted):
        panel = next(p for p in dashboard["panels"] if p["title"] == title)
        expr = panel["targets"][0]["expr"]
        ref = chr(65 + index)
        queries.append(
            {
                "refId": ref,
                "datasource": panel["datasource"],
                "expr": expr,
                "instant": True,
                "range": False,
                "format": "time_series",
                "intervalMs": 15000,
                "maxDataPoints": 1,
            }
        )
        panels.append({"title": title, "refId": ref, "expr": expr, "prometheus_value": prom(expr)})
    now = int(time.time() * 1000)
    result = get(
        GRAFANA + "/api/ds/query",
        headers,
        json.dumps(
            {"queries": queries, "from": str(now - 15 * 60 * 1000), "to": str(now)}
        ).encode(),
    )
    for panel in panels:
        item = result.get("results", {}).get(panel["refId"], {})
        values = []
        for frame in item.get("frames", []):
            for field, data in zip(
                frame.get("schema", {}).get("fields", []),
                frame.get("data", {}).get("values", []),
                strict=False,
            ):
                if field.get("type") == "number":
                    values.extend(v for v in data if v is not None and math.isfinite(float(v)))
        panel["grafana_values"] = values
        panel["query_status"] = item.get("status")
        panel["error"] = item.get("error")
        panel["live_data_pass"] = bool(values) and not item.get("error")
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "expected_final_run_counters": expected,
        "observed_counters": actual,
        "counters_match_final_run": actual == expected,
        "prometheus_targets": targets,
        "targets_up": len(targets) == 2 and all(t["health"] == "up" for t in targets),
        "grafana_dashboard_uid": dashboard["uid"],
        "grafana_panels": panels,
        "grafana_live_data_pass": all(p["live_data_pass"] for p in panels),
    }
    report["status"] = (
        "PASS"
        if report["counters_match_final_run"]
        and report["targets_up"]
        and report["grafana_live_data_pass"]
        else "FAIL"
    )
    (root / "final_live_telemetry.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report))
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

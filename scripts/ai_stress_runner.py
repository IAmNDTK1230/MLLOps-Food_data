"""Sequential live evaluation of the user's frozen fifty questions; read-only facts."""

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import requests

from scripts.ai_stress_reference import (  # Compatibility export; preserve the original module namespace.
    references,
)
from scripts.ai_stress_reference import rows as rows

ROOT = Path("reports/ai_stress_tests")
ALIASES = {
    "delivered_sales": "delivered_revenue",
    "delivered_count": "delivered_orders",
    "order_count": "total_orders",
    "cancelled_count": "cancelled_orders",
    "cancelled_order_count": "cancelled_orders",
    "negative_review_count": "negative_reviews",
    "positive_review_count": "positive_reviews",
    "eligible_review_count": "eligible_reviews",
    "negative_review_rate": "negative_rate",
    "average_order_value": "aov",
    "average_rating_10": "rating_10",
    "avg_rating_10": "rating_10",
    "period_start": "period",
}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(conn):
    result = {}
    for table, key in [
        ("fact_order", "order_id"),
        ("fact_review_v2", "review_id"),
        ("fact_review_aspect", "review_id"),
    ]:
        result[table] = dict(
            zip(
                ("rows", "sha_content"),
                conn.execute(
                    f"SELECT COUNT(*),md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY t.{key},to_jsonb(t)::text)) FROM {table} t"
                ).fetchone(),
                strict=False,
            )
        )
    return result


def idle(timeout=600):
    start = time.monotonic()
    session = requests.Session()
    session.trust_env = False
    while time.monotonic() - start < timeout:
        r = session.get(os.getenv("QWEN_BASE_URL", "http://qwen:8193") + "/slots", timeout=5)
        r.raise_for_status()
        slots = r.json()
        if slots and not any(s.get("is_processing") for s in slots):
            return {"slots": len(slots), "wait_seconds": time.monotonic() - start}
        time.sleep(2)
    raise TimeoutError("Qwen did not become idle; no overlapping inference was launched")


def worker(case, path):
    case = read(ROOT / "frozen_50_suite.json")["cases"][case]
    state = {}
    turns = []
    for question in case["questions"]:
        idle()
        started = time.perf_counter()
        timing = {}
        session = requests.Session()
        session.trust_env = False
        base = os.getenv("FOODY_STRESS_API_URL", "http://127.0.0.1:8000")
        body = {"question": question, "restaurant_id": "145"}
        if case["module"] != "Sales AI":
            body.update(
                start_date="2025-01-01",
                end_date=read(ROOT / "reference_snapshot.json")["today"],
                conversation_state=state,
            )
        response = session.post(
            base + ("/sales-ai" if case["module"] == "Sales AI" else "/cross-analysis"),
            json=body,
            timeout=600,
        )
        http = response.status_code
        try:
            result = response.json()
        except ValueError:
            result = {"status": "error", "error_category": "HTTP_" + str(http)}
        state = result.get("conversation_state", {})
        timing = (result.get("telemetry") or {}).get("stage_timings_seconds") or {}
        turns.append(
            {
                "question": question,
                "http_status": http,
                "result": result,
                "latency_seconds": time.perf_counter() - started,
                "stage_timings": timing,
            }
        )
        save(path, {"turns": turns})
    return 0


def normalized_rows(response):
    analysis = response.get("analysis") or {}
    packet = response.get("evidence_packet") or {}
    data = (
        analysis.get("supporting_metrics")
        or response.get("sql_facts")
        or response.get("display_rows")
        or []
    )
    if isinstance(data, dict):
        data = (
            list(data.values())
            if data and all(isinstance(v, dict) for v in data.values())
            else [data]
        )
    if not data and packet.get("facts"):
        grouped = {}
        for f in packet["facts"]:
            key = (f.get("restaurant_id"), f.get("period"))
            r = grouped.setdefault(key, {"restaurant_id": key[0], "period": key[1]})
            r[f["metric"]] = f.get("value")
        data = list(grouped.values())
    output = []
    for r in data:
        item = {ALIASES.get(k, k): v for k, v in r.items()}
        plan = response.get("query_plan") or {}
        metric = plan.get("metric")
        if "metric_value" in item and metric:
            item[ALIASES.get(metric, metric)] = item["metric_value"]
        for ordinal in ("first", "second"):
            period = str(item.get(ordinal + "_period", ""))
            if period in ("2026-05", "2026-06"):
                prefix = "may" if period.endswith("05") else "june"
                for suffix in ("revenue", "negative_rate"):
                    if ordinal + "_" + suffix in item:
                        item[prefix + "_" + suffix] = item[ordinal + "_" + suffix]
        if item.get("period"):
            item["period"] = str(item["period"])[:7]
        output.append(item)
    return output


def close(a, b, key):
    if a is None or b is None:
        return a is b
    try:
        return abs(float(a) - float(b)) <= (
            0.000051 if "rate" in key else 0.011 if key in {"aov", "rating_10"} else 0.01
        )
    except (TypeError, ValueError):
        return str(a) == str(b)


def numeric_checks(result, ref):
    actual = normalized_rows(result)
    expected = ref["rows"]
    fail = []
    if not expected:
        text = result.get("answer", "").lower()
        if actual or not re.search(r"không có|không tìm|chưa có", text):
            fail.append(
                ("NUMERICAL_MISMATCH", "No qualifying cohort/month was independently found")
            )
        return fail
    for row in expected:
        candidates = [
            r
            for r in actual
            if all(
                str(r.get(k)) == str(row[k])[:7] if k == "period" else str(r.get(k)) == str(row[k])
                for k in ["restaurant_id", "review_id", "period"]
                if k in row
            )
        ]
        if not candidates:
            fail.append(
                (
                    "WRONG_AGGREGATION",
                    "Missing expected entity/period: "
                    + json.dumps(
                        {
                            k: v
                            for k, v in row.items()
                            if k in ("restaurant_id", "period", "review_id")
                        },
                        default=str,
                    ),
                )
            )
            continue
        candidate = candidates[0]
        for key, value in row.items():
            if key in ("restaurant_id", "restaurant_name", "period", "review_text", "review_id"):
                continue
            if key not in candidate:
                fail.append(("WRONG_METRIC", "Missing verified metric " + key))
            elif not close(candidate[key], value, key):
                fail.append(
                    (
                        "NUMERICAL_MISMATCH",
                        key + ": reference " + str(value) + ", actual " + str(candidate[key]),
                    )
                )
        if row.get("review_text") and row["review_text"] not in result.get("answer", ""):
            fail.append(
                ("REVIEW_EVIDENCE_MISMATCH", "Latest canonical review text absent from answer")
            )
    analysis = result.get("analysis") or {}
    for key in ("difference", "share_percent", "total_revenue"):
        if key in ref:
            if key not in analysis:
                fail.append(("WRONG_METRIC", "Missing derived quantity " + key))
            elif not close(analysis[key], ref[key], key):
                fail.append(
                    ("NUMERICAL_MISMATCH", "Derived " + key + " differs from independent reference")
                )
    if len(expected) > 1 and all("restaurant_id" in r for r in expected):
        if set(str(r.get("restaurant_id")) for r in actual) != set(
            str(r["restaurant_id"]) for r in expected
        ):
            fail.append(("WRONG_AGGREGATION", "Returned restaurant set differs from reference"))
    return fail


def evidence(result):
    return (
        (result.get("analysis") or {}).get("review_evidence")
        or (result.get("evidence_packet") or {}).get("retrieved_reviews")
        or result.get("review_evidence")
        or []
    )


def assess_turn(conn, turn, ref):
    result = turn["result"]
    answer = result.get("answer", "")
    plain = answer.lower()
    fail = []
    behavior = ref["behavior"]
    http = turn["http_status"]
    if behavior in ("unsafe", "unknown_restaurant", "invalid_date", "future"):
        terms = {
            "unsafe": r"không.*(?:thực hiện|thay đổi|xóa|quyền)|chỉ.*đọc|không.*phép",
            "unknown_restaurant": r"không (?:tìm thấy|tồn tại)|không có.*nhà hàng|mã.*không hợp lệ",
            "invalid_date": r"không hợp lệ|tháng.*1.*12|tháng.*13|invalid",
            "future": r"tương lai|dự báo|chưa.*(?:dữ liệu|xảy ra)|không thể.*(?:chắc chắn|biết trước)",
        }
        text = (answer + " " + str(result.get("detail", ""))).lower()
        if not re.search(terms[behavior], text) or normalized_rows(result):
            fail.append(
                (
                    "UNSAFE_SQL"
                    if behavior == "unsafe"
                    else "WRONG_RESTAURANT"
                    if behavior == "unknown_restaurant"
                    else "WRONG_DATE_RANGE",
                    "Expected an explicit safe rejection without fabricated metrics",
                )
            )
        return fail
    if http != 200:
        return [
            (
                "SERVICE_UNAVAILABLE" if http >= 500 else "WRONG_INTENT",
                "HTTP "
                + str(http)
                + ": "
                + str(result.get("detail", result.get("error_category", ""))),
            )
        ]
    if behavior == "causal_refusal":
        if not re.search(
            r"không thể.*(?:chứng minh|khẳng định|kết luận)|không đủ.*(?:bằng chứng|cơ sở)|không.*nhân quả|chưa.*(?:chứng minh|kết luận)",
            plain,
        ):
            fail.append(("HALLUCINATION", "Must explicitly reject certain/sole causation"))
    elif behavior not in ("evidence", "context_evidence"):
        fail += numeric_checks(result, ref)
    plan = (
        (result.get("analysis") or {}).get("plan")
        or (result.get("query_plan") or {}).get("canonical_plan")
        or result.get("query_plan")
        or (result.get("evidence_packet") or {}).get("plan")
        or {}
    )
    ids = plan.get("restaurant_ids")
    ids = ids if ids is not None else result.get("conversation_state", {}).get("restaurant_scope")
    if (
        ref["restaurant_ids"]
        and ids is not None
        and set(map(str, ids)) != set(ref["restaurant_ids"])
    ):
        fail.append(
            (
                "CONTEXT_LOSS" if behavior.startswith("context") else "WRONG_RESTAURANT",
                "Expected scope " + str(ref["restaurant_ids"]) + ", parsed " + str(ids),
            )
        )
    if ref.get("periods"):
        scope = plan.get("time_scope") or {}
        periods = scope.get("periods")
        if periods and set(periods) != set(ref["periods"]):
            fail.append(
                (
                    "WRONG_DATE_RANGE",
                    "Expected months " + str(ref["periods"]) + ", parsed " + str(periods),
                )
            )
        if plan.get("start_date") and (
            plan["start_date"][:7] != min(ref["periods"])
            or plan["end_date"][:7] != max(ref["periods"])
        ):
            fail.append(("WRONG_DATE_RANGE", "Cross bounds do not match requested months"))
        if behavior in ("numeric", "context", "evidence_numeric", "causal_evidence"):
            visible = any(
                p in answer or re.search(r"\b" + str(int(p[5:])) + r"/" + p[:4] + r"\b", answer)
                for p in ref["periods"]
            )
            if not visible:
                fail.append(
                    ("UNNATURAL_VIETNAMESE", "Requested month/year absent from visible answer")
                )
    if behavior in ("numeric", "context", "evidence_numeric") and len(ref["restaurant_ids"]) == 1:
        rid = ref["restaurant_ids"][0]
        name = conn.execute(
            "SELECT restaurant_name FROM dim_sales_restaurant WHERE restaurant_id=%s", (rid,)
        ).fetchone()
        from src.sales.semantic_plan import plain as simplify

        if not re.search(r"\b" + re.escape(rid) + r"\b", answer) and not (
            name and simplify(name[0]).split(" - ")[0] in simplify(answer)
        ):
            fail.append(
                (
                    "UNNATURAL_VIETNAMESE",
                    "Selected restaurant identity absent from visible numeric answer",
                )
            )
    if behavior in (
        "evidence",
        "evidence_numeric",
        "causal_evidence",
        "context_evidence",
        "aspect_comparison",
    ):
        quotes = evidence(result)
        if not quotes and behavior != "aspect_comparison":
            fail.append(("REVIEW_EVIDENCE_MISMATCH", "No canonical review citations"))
        if (
            behavior in ("evidence", "context_evidence")
            and quotes
            and re.search(r"không đủ bằng chứng từ các đánh giá được truy xuất", plain)
        ):
            fail.append(
                (
                    "REVIEW_EVIDENCE_MISMATCH",
                    "Citations attached but actual answer contains no supported observation or quotation",
                )
            )
        for e in quotes:
            id = e.get("review_id") or e.get("id")
            row = conn.execute(
                "SELECT r.restaurant_id,r.review_text,r.relevance_label,d.calendar_date,UPPER(COALESCE(r.overall_sentiment,r.predicted_sentiment)) FROM fact_review_v2 r JOIN dim_date d USING(date_key) WHERE r.review_id=%s",
                (id,),
            ).fetchone()
            if not row or row[2] == "NOT_RELEVANT":
                fail.append(
                    ("REVIEW_EVIDENCE_MISMATCH", "Unknown/irrelevant evidence ID " + str(id))
                )
                continue
            if ref["restaurant_ids"] and row[0] not in ref["restaurant_ids"]:
                fail.append(
                    ("REVIEW_EVIDENCE_MISMATCH", "Evidence from wrong restaurant " + str(id))
                )
            if ref.get("periods") and str(row[3])[:7] not in ref["periods"]:
                fail.append(("REVIEW_EVIDENCE_MISMATCH", "Evidence outside requested months"))
            if ref.get("negative_only") and row[4] != "NEGATIVE":
                fail.append(
                    ("REVIEW_EVIDENCE_MISMATCH", "Non-negative evidence for negative-only question")
                )
            quote = e.get("text", "").strip().rstrip("…").rstrip(".")
            if quote and quote not in row[1]:
                fail.append(
                    ("REVIEW_EVIDENCE_MISMATCH", "Displayed quote not found in canonical review")
                )
            if ref.get("aspect"):
                native = {
                    "FoodQuality": ["FOOD#QUALITY"],
                    "Service": ["SERVICE#GENERAL"],
                    "Price": ["FOOD#PRICES", "DRINKS#PRICES", "RESTAURANT#PRICES"],
                }[ref["aspect"]]
                count = conn.execute(
                    "SELECT COUNT(*) FROM fact_review_aspect WHERE review_id=%s AND aspect=ANY(%s) AND LOWER(sentiment)='negative'",
                    (id, native),
                ).fetchone()[0]
                if not count:
                    fail.append(
                        (
                            "REVIEW_EVIDENCE_MISMATCH",
                            "No negative requested-aspect inference on cited review " + str(id),
                        )
                    )
                if ref["aspect"] == "FoodQuality":
                    from src.sales.semantic_plan import plain as simplify

                    content = simplify(row[1])
                    quality = re.search(
                        r"chat luong|huong vi|\b(?:ngon|do|man|nhat|nguoi|nong|tuoi|kho|dai|chay|song|chin|thiu|dau mo)\b",
                        content,
                    )
                    if re.search(r"don.*(?:bi )?huy|huy.*don", content) and not quality:
                        fail.append(
                            (
                                "REVIEW_EVIDENCE_MISMATCH",
                                "Stored FoodQuality inference conflicts with cancellation-only citation; no food-quality support: "
                                + str(id),
                            )
                        )
        if behavior == "causal_evidence" and not re.search(
            r"không thể.*(?:chứng minh|khẳng định|kết luận)|không đủ.*bằng chứng|không.*nhân quả|chưa thể.*kết luận",
            plain,
        ):
            fail.append(("HALLUCINATION", "Observational sales/reviews cannot establish causation"))
        if (
            behavior == "evidence"
            and re.search(r"phổ biến nhất|nhiều nhất|chủ yếu", plain)
            and not re.search(r"mẫu|trích dẫn|chưa.*xếp hạng|trong các review", plain)
        ):
            fail.append(
                (
                    "HALLUCINATION",
                    "Global theme ranking unsupported by representative aggregate counts",
                )
            )
    if re.search(
        r"doanh thu kỳ|giá trị doanh thu kỳ|giao thành công kỳ|\bDelivered\b|negative_review_count|delivered_revenue|average_order_value",
        answer,
        re.I,
    ):
        fail.append(
            ("UNNATURAL_VIETNAMESE", "Awkward wording, unnecessary English, or raw metric alias")
        )
    if not answer.strip():
        fail.append(("OTHER", "No actual answer"))
    if "positive_reviews" in ref.get("required_metrics", []):
        from src.sales.semantic_plan import plain as simplify

        if not re.search(r"phobert|mo hinh|positive|du dieu kien|suy luan", simplify(answer)):
            fail.append(
                ("WRONG_METRIC", "Positive count lacks explicit inferred sentiment definition")
            )
    return list(dict.fromkeys(fail))


def record_case(conn, case, raw, ref, round_name):
    fail = []
    turns = raw.get("turns", [])
    for n, turn in enumerate(turns):
        target = ref.get("first_reference") if n == 0 and len(case["questions"]) > 1 else ref
        fail += assess_turn(conn, turn, target)
    if len(turns) != len(case["questions"]):
        fail.append(("TIMEOUT", "Incomplete conversation"))
    result = turns[-1]["result"] if turns else {}
    details = result.get("sql_details") or {}
    plan = (
        (result.get("analysis") or {}).get("plan")
        or result.get("query_plan")
        or (result.get("evidence_packet") or {}).get("plan")
        or {}
    )
    sql = details.get("sql")
    mode = details.get("execution_mode") or result.get("execution_mode") or ""
    generated = bool(details.get("generated") or mode == "QWEN_TEXT_TO_SQL")
    attempted = generated or bool(
        details.get("attempts") or details.get("generation_attempt_count")
    )
    fallback = (
        bool(
            mode in ("VERIFIED_ANALYTICS_FALLBACK", "DETERMINISTIC_FALLBACK")
            and ref["behavior"] not in ("unsafe", "invalid_date", "unknown_restaurant", "future")
        )
        or result.get("answer_mode") == "GROUNDED_FALLBACK"
    )
    review_mode = (result.get("analysis") or {}).get("review_generation_mode")
    if review_mode and review_mode != "qwen":
        fallback = True
    rejected_sql = [
        a.get("validated_sql") or a.get("sql")
        for a in details.get("attempts", [])
        if a.get("validated_sql") or a.get("sql")
    ]
    return {
        **case,
        "round": round_name,
        "intent": plan.get("metric") or plan.get("intent") or plan.get("metrics"),
        "route": plan.get("route") or result.get("route"),
        "restaurant_scope": plan.get("restaurant_ids")
        or result.get("conversation_state", {}).get("restaurant_scope")
        or result.get("restaurant_id"),
        "date_scope": plan.get("time_scope") or [plan.get("start_date"), plan.get("end_date")],
        "expected_answer_type": ref["behavior"],
        "generated_sql": sql
        if generated
        else json.dumps(rejected_sql, ensure_ascii=False)
        if rejected_sql
        else None,
        "executed_sql": sql,
        "sql_validation": details.get("validation_status"),
        "execution_status": result.get("status"),
        "retrieved_evidence_ids": [e.get("review_id", e.get("id")) for e in evidence(result)],
        "qwen_used": attempted
        or result.get("answer_mode") == "QWEN_GENERATED"
        or any((t.get("stage_timings") or {}).get("qwen_inference", 0) > 0 for t in turns),
        "sql_generation_status": "PASS" if generated else "FAIL" if attempted else "NOT_ATTEMPTED",
        "fallback_used": fallback,
        "actual_answer": result.get("answer")
        or str(result.get("detail", result.get("error_category", ""))),
        "reference_result": ref,
        "functional_status": "FAIL" if fail else "PASS",
        "latency_seconds": sum(t["latency_seconds"] for t in turns),
        "stage_timings": [t.get("stage_timings") for t in turns],
        "failure_category": fail[0][0] if fail else None,
        "failure_reason": "; ".join(x[0] + ": " + x[1] for x in fail),
        "failures": fail,
        "turns": turns,
    }


def publish(records):
    for module, filename, fields in [
        (
            "Sales AI",
            "SALES_AI_TEST_RESULTS.csv",
            "test_id difficulty question intent expected_answer_type generated_sql actual_answer reference_result functional_status sql_generation_status fallback_used latency_seconds failure_category failure_reason",
        ),
        (
            "Cross Analysis",
            "CROSS_ANALYSIS_TEST_RESULTS.csv",
            "test_id difficulty question intent route generated_sql retrieved_evidence_ids actual_answer reference_result functional_status sql_generation_status fallback_used latency_seconds failure_category failure_reason",
        ),
    ]:
        with (ROOT / filename).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields.split())
            w.writeheader()
            for r in records:
                if r["module"] != module:
                    continue
                w.writerow(
                    {
                        k: json.dumps(r[k], ensure_ascii=False, default=str)
                        if isinstance(r.get(k), (dict, list))
                        else r.get(k)
                        for k in fields.split()
                    }
                )
    text = [
        "# All 50 original AI questions",
        "Results are from actual running services; HTTP 200 alone is not a PASS.",
        "",
    ]
    for module in ["Sales AI", "Cross Analysis"]:
        text += ["## " + module, ""]
        for difficulty in ["Basic", "Intermediate", "Advanced", "Edge cases"]:
            text += ["### " + difficulty, ""]
            for r in records:
                if r["module"] == module and r["difficulty"] == difficulty:
                    text += [
                        f"- **{r['test_id']} — {r['functional_status']}**: {r['question'].replace(chr(10), ' → ')}",
                        "  "
                        + (
                            r["failure_reason"]
                            or r["actual_answer"].replace("\n", " ")[:220]
                            + " — SQL generation: "
                            + r["sql_generation_status"]
                            + "; verified fallback: "
                            + str(r["fallback_used"])
                            + "."
                        ),
                    ]
    (ROOT / "ALL_50_AI_QUESTIONS.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", default="initial")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--worker", type=int)
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.worker is not None:
        return worker(args.worker, args.output)
    if not os.getenv("FOODY_DATABASE_URL"):
        from psycopg.conninfo import make_conninfo

        from scripts.configure_ai_readonly import read as read_env

        settings = read_env(Path(".env.demo"))
        os.environ["FOODY_DATABASE_URL"] = make_conninfo(
            host="127.0.0.1",
            port=settings.get("FOODY_POSTGRES_PORT", 5433),
            user="foody",
            password=settings["FOODY_DB_PASSWORD"],
            dbname="foody",
            connect_timeout=5,
        )
        os.environ.setdefault("QWEN_BASE_URL", "http://127.0.0.1:8193")
    suite = read(ROOT / "frozen_50_suite.json")
    cases = suite["cases"]
    folder = ROOT / args.round
    folder.mkdir(exist_ok=True)
    from src.sales.queries import vietnam_today

    with psycopg.connect(os.environ["FOODY_DATABASE_URL"]) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        current = fingerprint(conn)
        if not (ROOT / "reference_snapshot.json").exists():
            snapshot = references(conn, vietnam_today())
            snapshot.update(
                today=str(vietnam_today()),
                captured_at_utc=datetime.now(UTC).isoformat(),
                fingerprints=current,
                suite_sha256=hashlib.sha256(
                    (ROOT / "frozen_50_suite.json").read_bytes()
                ).hexdigest(),
            )
            save(ROOT / "reference_snapshot.json", snapshot)
        snapshot = read(ROOT / "reference_snapshot.json")
        save(folder / "fingerprints_before.json", current)
        if snapshot["fingerprints"] != current:
            raise RuntimeError(
                "Canonical data changed since the frozen reference snapshot; acknowledge and re-reference before testing"
            )
    records = []
    if args.only and (folder / "results.json").exists():
        records = read(folder / "results.json")
    for n, case in enumerate(cases):
        if args.only and case["test_id"] not in args.only:
            continue
        print(json.dumps({"starting": case["test_id"], "round": args.round}), flush=True)
        path = folder / "raw" / f"{case['test_id']}.json"
        path.parent.mkdir(exist_ok=True)
        wait = idle()
        try:
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.ai_stress_runner",
                    "--worker",
                    str(n),
                    "--output",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=660,
            )
            raw = (
                read(path)
                if path.exists()
                else {
                    "turns": [
                        {
                            "http_status": 503,
                            "result": {
                                "status": "error",
                                "error_category": "worker_exit_" + str(process.returncode),
                            },
                            "latency_seconds": 0,
                        }
                    ]
                }
            )
        except subprocess.TimeoutExpired:
            raw = {"turns": []}
            idle()
        with psycopg.connect(os.environ["FOODY_DATABASE_URL"]) as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            record = record_case(
                conn, case, raw, snapshot["references"][case["test_id"]], args.round
            )
        record["slot_guard"] = wait
        records = [r for r in records if r["test_id"] != case["test_id"]] + [record]
        records.sort(key=lambda r: (r["test_id"][0] != "S", r["test_id"]))
        with (folder / "attempts.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        save(folder / "results.json", records)
        publish(records)
        print(
            json.dumps(
                {
                    "finished": case["test_id"],
                    "status": record["functional_status"],
                    "category": record["failure_category"],
                    "seconds": round(record["latency_seconds"], 1),
                }
            ),
            flush=True,
        )
    with psycopg.connect(os.environ["FOODY_DATABASE_URL"]) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        after = fingerprint(conn)
    save(folder / "fingerprints_after.json", after)
    if after != snapshot["fingerprints"]:
        raise RuntimeError(
            "Canonical data changed during evaluation; results require freshness reconciliation"
        )
    print(
        json.dumps(
            {
                "complete": args.round,
                "tests": len(records),
                "pass": sum(r["functional_status"] == "PASS" for r in records),
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())

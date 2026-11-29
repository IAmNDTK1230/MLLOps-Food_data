"""Disabled-by-default dynamic-first path; no incompatible legacy-template fallback."""

import hashlib
import json
import os
from datetime import UTC, datetime
from threading import BoundedSemaphore
from time import perf_counter

import sqlglot

from src.sales.cross_sql import analytical_connection, execute, same_results
from src.sales.general_sql import (
    Proposal,
    SQLModel,
    check_plan,
    compile_metrics,
    grounded_prompt,
    validate_proposal,
)
from src.sales.semantic_plan import plain

SLOT = BoundedSemaphore(1)
TAXONOMY = {
    "E01": "INTENT",
    "E02": "ENTITY",
    "E03": "SCHEMA_GROUNDING",
    "E04": "SQL_GENERATION",
    "E05": "SQL_SEMANTIC",
    "E06": "EXECUTION",
    "E07": "FALLBACK",
    "E08": "SENTIMENT_MAPPING",
    "E09": "ANSWER",
    "E10": "STALE_DATA",
    "E11": "CACHE_SESSION",
    "E12": "TIMEOUT_MODEL",
}


def enabled():
    return os.getenv("FOODY_GENERAL_SQL_ENABLED", "false").lower() == "true"


def question_consistency(question, plan):
    """Independent explicit-language constraints; result equality cannot validate NLU."""
    from src.sales.general_sql import semantic_hints

    hints = semantic_hints(question)
    q = plain(question)
    if hints["metrics"] and set(plan.metrics) != set(hints["metrics"]):
        raise ValueError("explicit_metric_mismatch")
    if hints["grain"] and (
        plan.grain != hints["grain"] or set(plan.dimensions) != set(hints["dimensions"])
    ):
        raise ValueError("explicit_dimension_mismatch")
    if not hints["dimensions"] and not any(
        word in q
        for word in [
            "theo",
            "tung",
            "tach",
            "so sanh",
            "top",
            "cao nhat",
            "thap nhat",
            "xu huong",
            "bien dong",
        ]
    ):
        if plan.dimensions:
            raise ValueError("unrequested_aggregation_grain")


def answer(conn, question, *, selected_id=None, start=None, end=None, model=None):
    from src.sales.cross_repository import catalog
    from src.sales.queries import vietnam_today
    from src.sales.question_scope import explicit_restaurants
    from src.sales.text_to_sql import unsafe_request

    if unsafe_request(question) or not question.strip() or len(question) > 2000:
        raise ValueError("Chỉ hỗ trợ câu hỏi phân tích đọc dữ liệu tối đa 2.000 ký tự.")
    entities = catalog(conn)
    ids = explicit_restaurants(question, entities)
    q = plain(question)
    if len(ids) > 1 and not any(term in q for term in ["so sanh", "cac nha hang", "moi nha hang"]):
        return response(
            None, [], {}, "CLARIFICATION_REQUIRED", [{"code": "E02", "stage": "entity_resolution"}]
        )
    if not ids and selected_id and "toan he thong" not in q:
        ids = [str(selected_id)]
    today = vietnam_today()
    context = {
        "start": str(start or today.replace(month=1, day=1)),
        "end": str(end or today),
        "restaurant_ids": ids,
    }
    failures = []
    timings = {}
    if not SLOT.acquire(blocking=False):
        return response(None, [], {}, "INSUFFICIENT_DATA", [{"code": "E12", "stage": "model_busy"}])
    client = model
    try:
        backend = os.getenv("FOODY_CROSS_ANALYTICS_BACKEND", "postgres")
        with analytical_connection(backend) as (read_conn, dialect, tables):
            from src.sales.general_sql import COLUMNS

            actual_schema = {}
            for domain, columns in COLUMNS.items():
                cur = read_conn.cursor()
                try:
                    cur.execute(
                        "SELECT " + ",".join(columns) + " FROM " + tables[domain] + " LIMIT 0"
                    )
                    actual_schema[tables[domain]] = {
                        str(c[0]).lower(): str(c[1]) for c in cur.description
                    }
                    if set(actual_schema[tables[domain]]) != set(columns):
                        return response(
                            None,
                            [],
                            {},
                            "INSUFFICIENT_DATA",
                            [{"code": "E03", "stage": "schema_grounding"}],
                        )
                finally:
                    cur.close()
            schema_hash = hashlib.sha256(
                json.dumps(actual_schema, sort_keys=True).encode()
            ).hexdigest()
            protocol = os.getenv("FOODY_DYNAMIC_SQL_PROTOCOL", "v2")
            from src.sales.dynamic_sql_v2 import JsonClient, propose, validate_candidate

            system, user, _ = grounded_prompt(question, context, entities, tables)
            client = client or (JsonClient if protocol == "v2" else SQLModel)(
                os.getenv("QWEN_BASE_URL", "http://qwen:8193")
            )
            started = perf_counter()
            try:
                if protocol == "v2":
                    proposal, generation = propose(client, question, context, entities, tables)
                    usage = {
                        key: sum(a.get("usage", {}).get(key, 0) for a in generation["attempts"])
                        for key in ("prompt_tokens", "completion_tokens")
                    }
                else:
                    text, usage = client.generate(system, user)
                    proposal = Proposal.model_validate_json(text)
            except Exception as error:
                import requests

                failures.append(
                    {
                        "code": "E12" if isinstance(error, requests.RequestException) else "E04",
                        "stage": "sql_generation",
                        "category": type(error).__name__,
                    }
                )
                # No trustworthy plan exists; do not replace unseen questions with restaurant totals.
                return response(
                    None, [], {"schema_fingerprint": schema_hash}, "INSUFFICIENT_DATA", failures
                )
            finally:
                timings["qwen_generation"] = perf_counter() - started
            plan = proposal.plan
            check_plan(plan, context, entities)
            details = {
                "model_identifier": "existing accepted Qwen endpoint",
                "schema_fingerprint": schema_hash,
                "schema_selection": actual_schema,
                "usage": usage,
                "stage_latency_seconds": timings,
                "backend": backend,
                "failure_taxonomy": "v2",
                "dynamic_sql_protocol": protocol,
            }
            if protocol == "v2":
                # Content-free diagnostics only; raw prompts/proposals belong to
                # isolated evaluation artifacts, not public responses or traces.
                details["generation_attempt_count"] = len(generation["attempts"])
                details["correction_count"] = generation["corrections"]
            if plan.mode != "DYNAMIC_QWEN_SQL":
                return response(plan, [], details, plan.mode, [])
            try:
                question_consistency(question, plan)
            except ValueError:
                return response(
                    plan,
                    [],
                    details,
                    "CLARIFICATION_REQUIRED",
                    [{"code": "E01", "stage": "semantic_plan_question_consistency"}],
                )
            reference = compile_metrics(plan, tables)
            reference = sqlglot.transpile(reference, read="snowflake", write=dialect)[0]
            expected = execute(read_conn, reference, dialect)
            rows = expected
            mode = "FALLBACK"
            try:
                candidate = (validate_candidate if protocol == "v2" else validate_proposal)(
                    proposal, context, entities, tables
                )
                candidate = sqlglot.transpile(candidate, read="snowflake", write=dialect)[0]
                actual = execute(read_conn, candidate, dialect)
                if not same_results(actual, expected):
                    raise ValueError("result_equivalence")
                rows = actual
                mode = "DYNAMIC_QWEN_SQL"
                details["sql"] = candidate
            except Exception as error:
                failures.append(
                    {
                        "code": "E05",
                        "stage": "semantic_or_execution",
                        "category": type(error).__name__,
                    }
                )
                details["sql"] = reference
            details.update(
                validation_status="PASS",
                execution_status="PASS",
                semantic_verification="PASS_REFERENCE_PLAN",
                answer_validation="deterministic rendering of executed rows",
            )
            return response(plan, rows, details, mode, failures)
    except Exception as error:
        return response(
            None,
            [],
            {"stage_latency_seconds": timings},
            "INSUFFICIENT_DATA",
            [
                *failures,
                {"code": "E06", "stage": "source_or_execution", "category": type(error).__name__},
            ],
        )
    finally:
        if client is not None and model is None:
            client.close()
        SLOT.release()


def response(plan, rows, details, mode, failures):
    from src.sales.vietnamese import rows_text

    details.update(
        actual_mode=mode,
        failures=failures,
        failure_taxonomy="v2",
        generated=mode == "DYNAMIC_QWEN_SQL",
        execution_mode="QWEN_TEXT_TO_SQL"
        if mode == "DYNAMIC_QWEN_SQL"
        else "VERIFIED_ANALYTICS_FALLBACK"
        if mode == "FALLBACK"
        else mode,
    )
    answer = (
        rows_text(rows)
        if rows
        else "Cần làm rõ nhà hàng hoặc phạm vi."
        if mode == "CLARIFICATION_REQUIRED"
        else "Chưa thể trả lời đáng tin cậy từ schema, phép tính và nguồn dữ liệu hiện có."
    )
    if mode == "FALLBACK":
        answer = (
            "SQL do model sinh chưa đạt kiểm chứng; các số dưới đây dùng metric compiler trên cùng plan, không phải thành công của Qwen.\n\n"
            + answer
        )
    data = plan.model_dump() if plan else {}
    data.update(
        start_date=data.get("start", ""),
        end_date=data.get("end", ""),
        year_resolution="validated selected context",
        metric=",".join(data.get("metrics", [])),
    )
    now = datetime.now(UTC).isoformat()
    return {
        "status": "ok" if rows else mode.lower(),
        "answer": answer,
        "answer_mode": mode,
        "execution_mode": details["execution_mode"],
        "sql_details": details,
        "display_rows": rows,
        "sql_facts": rows,
        "query_plan": data,
        "analysis": {
            "plan": data,
            "supporting_metrics": rows,
            "review_evidence": [],
            "freshness": {
                "structured_source": details.get("backend"),
                "checked_at_utc": now,
                "data_timestamps": None,
            },
        },
        "conversation_state": {
            "restaurant_scope": data.get("restaurant_ids", []),
            "period_scope": [data.get("start"), data.get("end")],
        },
    }

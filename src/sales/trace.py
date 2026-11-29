"""Bounded, redacted operator traces in a separate local SQLite store."""

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import sqlglot
from sqlglot import exp

from src.monitoring.ai_timing import capture

ACTIVE = ContextVar("analytics_trace", default=False)
ERRORS = {f"E{i:02}": label for i, label in enumerate([
    "INTENT_PARSING", "ENTITY_RESOLUTION", "SQL_GENERATION", "SEMANTIC_VALIDATION",
    "DATA_OR_QUERY_FILTER", "FALLBACK_ROUTING", "SENTIMENT_MAPPING", "RAG_RETRIEVAL",
    "ANSWER_GENERATION", "CACHE_OR_SESSION_STATE"], 1)}


class AnalyticsFailure(ValueError):
    def __init__(self, code, message):
        self.trace_error_codes = [code] if code in ERRORS else ["E09"]
        super().__init__(message)


def classify(error):
    text = str(error).casefold()
    if any(x in text for x in ['nhà hàng', 'chi nhánh', 'restaurant_scope']):
        return ['E02']
    if 'sentiment' in text:
        return ['E04', 'E07']
    if any(x in text for x in ['aggregation_grain', 'result_columns', 'semantic']):
        return ['E04']
    if any(x in text for x in ['database', 'credentials', 'restricted_role', 'nguồn phân tích']):
        return ['E05']
    if 'fallback' in text:
        return ['E06']
    if 'retrieval' in text or 'rag_' in text:
        return ['E08']
    if 'cache' in text or 'session' in text:
        return ['E10']
    return ['E01'] if isinstance(error, ValueError) else ['E09']


def path():
    return Path(os.getenv("FOODY_ANALYTICS_TRACE_PATH", "state/analytics_traces.sqlite3"))


def safe_sql(statement):
    if not statement:
        return None
    try:
        tree = sqlglot.parse_one(statement)
        return tree.transform(lambda n: exp.Placeholder() if isinstance(n, exp.Literal) else n).sql()[:8000]
    except Exception:
        return "[unparseable SQL redacted]"


def store(trace):
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(target, timeout=2)) as db, db:
        if os.name != "nt":
            target.chmod(0o600)
        db.execute("CREATE TABLE IF NOT EXISTS traces(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
        db.execute("INSERT INTO traces VALUES(?,?,?)", (trace["request_id"], trace["trace_timestamp"], json.dumps(trace, ensure_ascii=False, default=str)))
        db.execute("DELETE FROM traces WHERE created_at < strftime('%Y-%m-%dT%H:%M:%S','now','-7 days') OR id NOT IN (SELECT id FROM traces ORDER BY created_at DESC,id DESC LIMIT 500)")


def lookup(identifier):
    if len(identifier) != 32 or any(c not in '0123456789abcdef' for c in identifier) or not path().exists():
        return None
    with closing(sqlite3.connect(path().resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT payload FROM traces WHERE id=? AND created_at >= strftime('%Y-%m-%dT%H:%M:%S','now','-7 days')", (identifier,)).fetchone()
    return json.loads(row[0]) if row else None


def traced(scope):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if ACTIVE.get():
                return fn(*args, **kwargs)
            import inspect
            bound = inspect.signature(fn).bind(*args, **kwargs).arguments
            question = str(bound.get("question", ""))
            supplied = {**(bound.get("kwargs") or {}), **bound}
            filters = {}
            for key in ('restaurant_id', 'selected_id', 'start', 'end', 'start_date', 'end_date'):
                value = supplied.get(key)
                if value is not None:
                    filters[key] = str(value) if re.fullmatch(r'\d{1,20}|\d{4}-\d{2}-\d{2}', str(value)) else '[redacted/invalid]'
            trace = {"request_id": uuid4().hex, "trace_timestamp": datetime.now(UTC).isoformat(),
                     "scope": scope, "question": "[redacted]", "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
                     "cache": "NOT_USED_BY_TRACE", "error_codes": [], "final_status": "error"}
            trace['selected_filters'] = filters
            token = ACTIVE.set(True)
            started = perf_counter()
            result = None
            timings = {}
            try:
                with capture(reuse=True) as timings:
                    result = fn(*args, **kwargs)
                details = result.get("sql_details") or {}
                plan = (result.get("analysis") or {}).get("plan") or result.get("query_plan") or {}
                rows = (result.get("analysis") or {}).get("supporting_metrics") or result.get("display_rows") or result.get("sql_facts") or []
                if isinstance(rows, dict):
                    rows = [rows]
                mode = details.get("execution_mode") or result.get("execution_mode") or result.get("answer_mode")
                trace.update(normalized_intent=plan, entity_resolution=plan.get("restaurant_ids"),
                             metric=plan.get("metric"), sentiment=plan.get("sentiment"), time_granularity=plan.get("dimension"),
                             date_range=[plan.get("start_date"), plan.get("end_date")], top_n=plan.get("limit"),
                             sql_path=mode or "OTHER", sql_template=safe_sql(details.get("sql")),
                             parameter_summary={str(k): "[bound]" for k in (details.get("parameters") or {})},
                             sql_validation=details.get("validation_status", "NOT_REPORTED"),
                             sql_execution=details.get("execution_status", "NOT_REPORTED"),
                             semantic_validation=details.get("semantic_verification", "NOT_REPORTED"),
                             answer_validation=details.get("answer_validation", "NOT_REPORTED"),
                             row_count=len(rows), result_columns=sorted(rows[0]) if rows else [],
                             rag_status="PRESENT" if result.get("review_evidence") or (result.get("analysis") or {}).get("review_evidence") else "NOT_USED_OR_NO_EVIDENCE",
                             stage_latency_seconds={**timings, **details.get("stage_latency_seconds", {})}, final_status=result.get("status", "returned"))
                trace['error_taxonomy']=details.get('failure_taxonomy','legacy-v1')
                trace['actual_mode']=details.get('actual_mode',mode)
                if details.get('failure_taxonomy')=='v2':
                    trace['failures_v2']=details.get('failures',[])
                    trace['first_failure_v2']=trace['failures_v2'][0] if trace['failures_v2'] else None
                    trace['schema_selection']=details.get('schema_selection')
                    trace['schema_fingerprint']=details.get('schema_fingerprint')
                    trace['model_identifier']=details.get('model_identifier')
                rejected = [a.get("reason") for a in details.get("attempts", []) if a.get("status") == "REJECTED"]
                trace["fallback_reasons"] = [x if x in {"aggregation_grain", "result_columns", "result_shape_or_semantic_mismatch", "period_scope", "restaurant_scope", "sentiment_definition", "query_rejected"} else "query_rejected" for x in rejected]
                trace["failed_stages"] = [a.get('failed_stage', 'NOT_REPORTED') for a in details.get('attempts', []) if a.get('status') == 'REJECTED']
                for failed_stage in trace['failed_stages']:
                    code = {'sql_generation':'E03', 'sql_validation':'E04', 'sql_execution':'E05', 'semantic_validation':'E04'}.get(failed_stage, 'E04')
                    if code not in trace['error_codes']:
                        trace['error_codes'].append(code)
                if not rows and details.get("sql"):
                    trace["error_codes"].append("E05")
                result["request_id"] = trace["request_id"]
                return result
            except ValueError as error:
                trace["error_codes"].extend(getattr(error, 'trace_error_codes', classify(error)))
                raise
            except Exception as error:
                trace["error_codes"].extend(classify(error))
                raise
            finally:
                trace["total_seconds"] = perf_counter() - started
                trace.setdefault('stage_latency_seconds', timings)
                ACTIVE.reset(token)
                try:
                    store(trace)
                except (OSError, sqlite3.Error):
                    if isinstance(result, dict):
                        result["trace_status"] = "UNAVAILABLE"
        return wrapped
    return decorate

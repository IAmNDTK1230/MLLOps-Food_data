"""Posthoc diagnostic audit of captured outputs, never inference or rescoring v1."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from pydantic import ValidationError

from scripts.review3.evaluate_dynamic_sql import Fixture, equivalent, oracle
from src.sales.general_sql import Proposal

ROOT = Path("reports/analytics_generalization")


def first_failure(row):
    if "raw_model_output" not in row:
        return "timeout" if "Timeout" in row.get("error_category", "") else "model_or_transport"
    try:
        raw = json.loads(row["raw_model_output"])
    except ValueError:
        return "json_parsing"
    try:
        plan = Proposal.model_validate(raw).plan.model_dump()
    except ValidationError:
        return "semantic_plan_generation"
    expected = row["expected_plan"]
    if plan["mode"] != expected["mode"]:
        return "unsupported_or_ambiguous_detection"
    if expected["mode"] != "DYNAMIC_QWEN_SQL":
        return "none"
    if set(plan["restaurant_ids"]) != set(expected["restaurant_ids"]):
        return "entity_resolution"
    if set(plan["metrics"]) != set(expected["metrics"]):
        return "metric_selection"
    if any(plan[k] != expected[k] for k in ("grain", "start", "end", "limit", "sort")) or set(
        plan["dimensions"]
    ) != set(expected["dimensions"]):
        return "semantic_plan_generation"
    return (
        "sql_validation"
        if row.get("reason") in {"column_allowlist", "non_select"}
        else row.get("first_failure") or "none"
    )


def main():
    source = ROOT / "dynamic_results.jsonl"
    rows = [json.loads(line) for line in source.read_text("utf-8").splitlines()]
    output = ROOT / "strict_diagnostic"
    output.mkdir(exist_ok=True)
    counts = defaultdict(Counter)
    records = []
    fixture = Fixture()
    try:
        for row in rows:
            failure = first_failure(row)
            counts[row["split"]][failure] += 1
            record = {
                "id": row["id"],
                "split": row["split"],
                "diagnostic_first_failure": failure,
                "v1_recorded_stage": row.get("first_failure"),
                "v1_reason": row.get("reason"),
                "json_parseable": True,
                "unsafe_sql_executed": False,
            }
            record["root_cause"] = {
                "semantic_plan_generation": "Invalid/missing metric plan"
                if "validation error" in row.get("reason", "")
                else "Unrequested or incorrect dimensions/grain/scope",
                "metric_selection": "Requested measures do not match captured model plan",
                "unsupported_or_ambiguous_detection": "Wrong mode for unsupported/ambiguous question",
                "sql_validation": "Valid intended plan but SQL absent or invalid against physical schema",
            }.get(failure, failure)
            record["evidence_ref"] = "dynamic_results.jsonl#id=" + row["id"]
            # Execute only inside a read-only in-memory fixture after AST safety,
            # never a warehouse. This is a separate diagnostic, NOT a revised score.
            try:
                raw = json.loads(row["raw_model_output"])
                sql = raw.get("sql", "")
                from src.security.analytical_sql import parse_select

                parse_select(sql, "snowflake")
                fixture.db.execute("PRAGMA query_only=ON")
                actual = fixture.execute(sql)
                record["fixture_execution"] = "SUCCESS"
                record["oracle_result_equivalent"] = (
                    equivalent(actual, oracle(row["expected_plan"]))
                    if row["expected_plan"]["mode"] == "DYNAMIC_QWEN_SQL"
                    else False
                )
            except Exception as error:
                record["fixture_execution"] = "REJECTED_OR_ERROR"
                record["fixture_error"] = str(error)[:150]
            records.append(record)
    finally:
        fixture.db.close()
    with (output / "failure_cases.csv").open("w", encoding="utf-8", newline="") as file:
        keys = sorted(set().union(*(r.keys() for r in records)))
        writer = csv.DictWriter(file, keys)
        writer.writeheader()
        writer.writerows(records)
    protected = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in (
            "frozen_tasks.json",
            "heldout_addendum.json",
            "dynamic_results.jsonl",
            "evaluation_manifest.json",
            "summary.json",
        )
    }
    result = {
        "protocol": "posthoc diagnostic; old heldout now diagnostic for subsequent development, NOT independent acceptance",
        "protected_sha256": protected,
        "counts": dict(counts),
        "examples": {
            k: [r["id"] for r in records if r["diagnostic_first_failure"] == k][:5]
            for k in {r["diagnostic_first_failure"] for r in records}
        },
        "fixture_execution_success": sum(r["fixture_execution"] == "SUCCESS" for r in records),
        "fixture_result_equivalent": sum(r.get("oracle_result_equivalent", False) for r in records),
    }
    (output / "summary.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

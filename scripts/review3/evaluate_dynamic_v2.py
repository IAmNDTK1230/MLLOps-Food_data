"""Bounded DEVELOPMENT-only actual model evaluation. Never reads held-out cases."""

import hashlib
import json
import math
import statistics
from pathlib import Path
from time import perf_counter

from scripts.review3.evaluate_dynamic_sql import CAT, ROOT, TABLES, Fixture, equivalent, oracle
from src.sales.dynamic_sql_v2 import JsonClient, propose, validate_candidate
from src.sales.general_sql import SemanticPlan, compile_metrics

OUTPUT = ROOT / "v2_development"
IDS = ("D01", "D02", "D06", "D11", "D16", "D22", "D39", "D40")


def plan_equal(actual, expected):
    if actual["mode"] != expected["mode"]:
        return False
    if expected["mode"] != "DYNAMIC_QWEN_SQL":
        return True
    return all(
        set(actual[k]) == set(expected[k]) for k in ("metrics", "dimensions", "restaurant_ids")
    ) and all(actual[k] == expected[k] for k in ("grain", "start", "end", "limit", "sort"))


def summary(rows):
    supported = [r for r in rows if r["expected_mode"] == "DYNAMIC_QWEN_SQL"]
    times = sorted(r["seconds"] for r in rows)
    n = len(rows)
    result = {
        "split": "development only; diagnostic, not generalization",
        "n": n,
        "planned_n": len(IDS),
        "complete_bounded_subset": n == len(IDS),
        "full_development": "NOT RUN",
        "new_unseen_holdout": "NOT AVAILABLE / NOT RUN",
        "structured_case_success": sum(r["structured"] for r in rows),
        "plan_correct": sum(r.get("plan_correct", False) for r in rows),
        "dynamic_qwen_only_supported_correct": sum(
            r.get("dynamic_correct", False) for r in supported
        ),
        "supported_denominator": len(supported),
        "dynamic_execution_success": sum(r.get("execution_success", False) for r in supported),
        "dynamic_result_equivalent": sum(r.get("result_equivalent", False) for r in supported),
        "compiler_on_model_plan_correct": sum(
            r.get("model_compiler_correct", False) for r in supported
        ),
        "compiler_on_oracle_plan_correct": sum(
            r.get("oracle_compiler_correct", False) for r in supported
        ),
        "verified_sql_accepted_correct": sum(
            r.get("verified_sql_correct", False) for r in supported
        ),
        "hybrid_policy_replay_correct": sum(r.get("hybrid_correct", False) for r in rows),
        "hybrid_production_acceptance": "NOT TESTED",
        "unsupported_correct": sum(
            r.get("plan_correct", False) for r in rows if r["expected_mode"] != "DYNAMIC_QWEN_SQL"
        ),
        "unsupported_denominator": sum(r["expected_mode"] != "DYNAMIC_QWEN_SQL" for r in rows),
        "timeout_cases": sum(r.get("timeout", False) for r in rows),
        "truncated_cases": sum(r.get("truncated", False) for r in rows),
        "p50_seconds": statistics.median(times) if n else None,
        "p95_seconds": times[math.ceil(n * 0.95) - 1] if n else None,
        "answer_accuracy": "Deterministic rendering only; not independently human-scored",
    }
    (OUTPUT / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


def main():
    # Deliberately select only the development branch, never inject any gold plan
    # into model calls. Gold is accessed solely after the captured proposal.
    tasks = json.loads((ROOT / "frozen_tasks.json").read_bytes())["development"]
    selected = [c for c in tasks if c["id"] in IDS]
    OUTPUT.mkdir(exist_ok=True)
    manifest = {
        "ids": IDS,
        "split": "development",
        "max_cases": len(IDS),
        "concurrency": 1,
        "max_corrections_per_case": 1,
        "max_generation_tokens_plan": 192,
        "max_generation_tokens_sql": 384,
        "original_heldout_status": "DIAGNOSTIC for future development; new unseen set required before generalization claim",
        "source_sha256": {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (Path("src/sales/dynamic_sql_v2.py"), Path(__file__))
        },
        "dataset_sha256": hashlib.sha256((ROOT / "frozen_tasks.json").read_bytes()).hexdigest(),
    }
    manifest = json.loads(json.dumps(manifest))
    m = OUTPUT / "manifest.json"
    if m.exists() and json.loads(m.read_text()) != manifest:
        raise ValueError(
            "Development protocol changed; preserve prior results and version a new output path"
        )
    m.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    target = OUTPUT / "results.jsonl"
    rows = (
        [json.loads(x) for x in target.read_text("utf-8").splitlines()] if target.exists() else []
    )
    done = {r["id"] for r in rows}
    fixture = Fixture()
    client = JsonClient()
    try:
        for task in selected:
            if task["id"] in done:
                continue
            start = perf_counter()
            row = {"id": task["id"], "expected_mode": task["expected"]["mode"], "structured": False}
            try:
                proposal, evidence = propose(client, task["question"], task["context"], CAT, TABLES)
                row.update(proposal=proposal.model_dump(), evidence=evidence, structured=True)
                row["plan_correct"] = plan_equal(proposal.plan.model_dump(), task["expected"])
                if proposal.plan.mode == "DYNAMIC_QWEN_SQL":
                    expected = (
                        oracle(task["expected"])
                        if task["expected"]["mode"] == "DYNAMIC_QWEN_SQL"
                        else []
                    )
                    try:
                        sql = validate_candidate(proposal, task["context"], CAT, TABLES)
                        actual = fixture.execute(sql)
                        row.update(
                            execution_success=True,
                            actual_rows=actual,
                            result_equivalent=equivalent(actual, expected),
                        )
                        row["dynamic_correct"] = row["plan_correct"] and row["result_equivalent"]
                        compiled = fixture.execute(compile_metrics(proposal.plan, TABLES))
                        row["verified_sql_correct"] = row["dynamic_correct"] and equivalent(
                            actual, compiled
                        )
                    except Exception as error:
                        row.update(
                            first_failure="sql_validation_or_execution", error=str(error)[:150]
                        )
                    row["model_compiler_correct"] = row["plan_correct"] and equivalent(
                        fixture.execute(compile_metrics(proposal.plan, TABLES)), expected
                    )
                row["hybrid_correct"] = (
                    row.get("dynamic_correct", False)
                    or row.get("model_compiler_correct", False)
                    or (proposal.plan.mode != "DYNAMIC_QWEN_SQL" and row["plan_correct"])
                )
            except Exception as error:
                row.update(
                    first_failure=getattr(error, "stage", "transport"),
                    error=str(error)[:150],
                    evidence=getattr(error, "evidence", {}),
                    timeout="Timeout" in type(error).__name__,
                    truncated="truncation" in str(error),
                )
            if task["expected"]["mode"] == "DYNAMIC_QWEN_SQL":
                gold = SemanticPlan.model_validate(task["expected"])
                row["oracle_compiler_correct"] = equivalent(
                    fixture.execute(compile_metrics(gold, TABLES)), oracle(task["expected"])
                )
            row["seconds"] = perf_counter() - start
            with target.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            rows.append(row)
            print(
                json.dumps(
                    {
                        k: row.get(k)
                        for k in (
                            "id",
                            "plan_correct",
                            "dynamic_correct",
                            "first_failure",
                            "seconds",
                        )
                    }
                ),
                flush=True,
            )
            if sum(r.get("timeout", False) for r in rows[-2:]) == 2:
                break
    finally:
        client.close()
        fixture.db.close()
    summary(rows)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", default=",".join(IDS))
    parser.add_argument("--output-name", default="v2_development")
    args = parser.parse_args()
    IDS = tuple(args.ids.split(","))
    if (
        not 1 <= len(IDS) <= 8
        or len(set(IDS)) != len(IDS)
        or any(
            not x.startswith("D") or not x[1:].isdigit() or not 1 <= int(x[1:]) <= 40 for x in IDS
        )
    ):
        raise ValueError("Development-only bounded IDs required")
    if not args.output_name.startswith("v2_") or any(
        c not in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in args.output_name
    ):
        raise ValueError("Invalid result directory")
    OUTPUT = ROOT / args.output_name
    main()

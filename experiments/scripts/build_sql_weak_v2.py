"""Correct reference semantics BEFORE v2 training. Preserve v1 evidence/memberships.

Source contains Delivered/Cancelled/Refunded plus uppercase variants. V1's
case-sensitive uppercase predicates were semantically wrong despite executing.
No production writes, CSV reload, duplicate SQLite or replacement holdout.
"""

import collections
import csv
import json
import math
import re
import sqlite3

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN as CAMPAIGN,
)
from experiments.scripts.common import ROOT, finish, identity, metric, run_start, sha, write


def main():
    old = ROOT / "experiments/datasets/private/sql_weak_v1"
    new = ROOT / "experiments/datasets/private/sql_weak_v2"
    new.mkdir(parents=True, exist_ok=True)
    db = old / "canonical_snapshot.sqlite"
    source = ROOT / "data/cloud_export/orders_canonical.csv"
    v1 = json.loads(
        (ROOT / "experiments/datasets/manifests/sql_weak_v1.json").read_text(encoding="utf-8")
    )
    assert sha(source) == v1["source_csv_sha256"]
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        status_counts = dict(
            conn.execute("SELECT order_status,COUNT(*) FROM fact_order GROUP BY order_status")
        )
        scopes = {}
        parts = {}
        for split in ["train", "validation", "test"]:
            p = old / (split + ".jsonl")
            assert sha(p) == v1["splits"][split]["sha256"]
            rows = [json.loads(s) for s in p.read_text(encoding="utf-8").splitlines()]
            parts[split] = rows
            for row in rows:
                scopes[(row["restaurant_id"], tuple(row["date_range"]))] = []
        # Independent reference guard: Python aggregates from the frozen CSV,
        # not the SQL queries being checked. No canonical database modification.
        with source.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                restaurant = row["restaurant_id"]
                date = int(row["date_key"])
                for key in [
                    (restaurant, (20250101, 20251231)),
                    (restaurant, (20260101, 20260630)),
                    (restaurant, (20260701, 20261123)),
                ]:
                    if key not in scopes or not key[1][0] <= date <= key[1][1]:
                        continue
                    value = (
                        row["total_amount"]
                        if row["total_amount"] not in ("", "\\N")
                        else row["sales_amount"]
                    )
                    amount = None if value in ("", "\\N") else float(value)
                    scopes[key].append((row["order_status"], amount))

        def independent(row):
            data = scopes[(row["restaurant_id"], tuple(row["date_range"]))]
            family = row["scenario"]
            amounts = [v for _, v in data if v is not None]
            delivered = [v for s, v in data if s.upper() == "DELIVERED"]
            cancelled = [v for s, v in data if s.upper() == "CANCELLED"]
            if family == "count_all":
                return [[len(data)]]
            if family == "count_delivered":
                return [[len(delivered)]]
            if family == "cancelled_count":
                return [[len(cancelled)]]
            if family == "average_value":
                return [[sum(amounts) / len(amounts)]]
            if family == "max_value":
                return [[max(amounts)]]
            if family == "min_value":
                return [[min(amounts)]]
            if family == "sum_delivered":
                return [[sum(v for v in delivered if v is not None)]]
            if family == "cancelled_value":
                return [[sum(v for v in cancelled if v is not None)]]
            if family == "delivered_share":
                return [[100 * len(delivered) / len(data)]]
            if family == "cancelled_share":
                return [[100 * len(cancelled) / len(data)]]
            if family == "status_breakdown":
                return [
                    list(item) for item in sorted(collections.Counter(s for s, _ in data).items())
                ]
            raise ValueError(family)

        manifests = {}
        changed = {}
        zero_references = {}
        for split, rows in parts.items():
            changed[split] = 0
            corrected = []
            for row in rows:
                sql = re.sub(
                    r"(?<![\w(])order_status='(DELIVERED|CANCELLED)'",
                    r"UPPER(order_status)='\1'",
                    row["completion"],
                )
                reference = [list(r) for r in conn.execute(sql).fetchall()]
                expected = independent(row)
                assert len(reference) == len(expected)
                for actual, wanted in zip(reference, expected, strict=False):
                    assert len(actual) == len(wanted)
                    for a, b in zip(actual, wanted, strict=False):
                        if isinstance(b, (float, int)):
                            assert a is not None and math.isclose(
                                a, b, rel_tol=1e-9, abs_tol=0.011
                            ), (split, row["id"], "Independent reference mismatch")
                        else:
                            assert a == b
                changed[split] += reference != row["reference_rows"]
                messages = [dict(m) for m in row["messages"]]
                messages[0]["content"] += (
                    " Observed status values: Delivered, Cancelled, Refunded, with uppercase variants. Compare status case-insensitively using UPPER(order_status). Preserve the stored status text when grouping."
                )
                corrected.append(
                    {
                        **row,
                        "messages": messages,
                        "completion": sql,
                        "reference_rows": reference,
                        "label_source": "weak authored SQL; status semantics corrected and independently checked against Python aggregates; not human QA",
                    }
                )
            path = new / (split + ".jsonl")
            body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in corrected)
            if path.exists():
                assert path.read_text(encoding="utf-8") == body
            else:
                path.write_text(body, encoding="utf-8")
            assert [r["id"] for r in corrected] == [r["id"] for r in rows]
            zero_references[split] = sum(r["reference_rows"] in ([[0]], [[0.0]]) for r in corrected)
            manifests[split] = {
                "n": len(corrected),
                "file": str(path.relative_to(ROOT)),
                "sha256": sha(path),
                "membership_sha256": identity([r["id"] for r in corrected]),
                "declared_families_v1": v1["splits"][split]["scenarios"],
                "realized_families": dict(collections.Counter(r["scenario"] for r in corrected)),
                "restaurant_count": len({r["restaurant_id"] for r in corrected}),
                "dates": v1["splits"][split]["dates"],
                "independent_python_reference_guard_passed": True,
            }
    result = {
        "dataset": "sql_weak_v2",
        "supervision": "WEAK_SYNTHETIC_VERIFIED_SQL_NOT_HUMAN_QA",
        "source_csv_sha256": sha(source),
        "source_order_rows": 405409,
        "sqlite_snapshot_reused": str(db.relative_to(ROOT)),
        "sqlite_snapshot_sha256": sha(db),
        "reference_engine": "Read-only SQLite; independently checked against frozen CSV Python aggregates",
        "splits": manifests,
        "original_memberships_preserved": True,
        "source_status_counts": status_counts,
        "changed_reference_answers": changed,
        "zero_scalar_reference_answers": zero_references,
        "v1_status": "INVALID_REFERENCE_SEMANTICS_CASE_SENSITIVITY",
        "schema_prompt_correction": "Explicit observed status vocabulary/case handling in BOTH train and evaluation. All before/after prompts must be regenerated for v2; v1 generations are not reused.",
        "test_disclosure": "Same predeclared weak memberships/questions with corrected semantics after v1 test exposure. Corrective re-evaluation, not a pristine independent test. No test-driven hyperparameter change; repeat the predeclared search on corrected DEV only.",
        "limitations": [
            "Weak authored templates, not independent human QA",
            "TRAIN realized5families and TEST realized2families; do not report allowed-family lists as realized coverage",
            "Existing CSV snapshot, not current live PostgreSQL",
            "No source data, database, model or RAG index mutated",
        ],
    }
    target = ROOT / "experiments/datasets/manifests/sql_weak_v2.json"
    write(target, result, immutable=True)
    write(
        ROOT / "experiments/manifests/sql_weak_v1_invalidation.json",
        {
            "status": result["v1_status"],
            "reason": "Case-sensitive uppercase predicates on mostly title-case source values; execution success alone did not validate business semantics",
            "affected_dataset": "sql_weak_v1",
            "affected_run_groups": [
                "qwen-before-after",
                "qwen-qlora-sweep",
                "qwen-qlora-final",
                "text-to-sql",
            ],
            "raw_metrics_preserved": True,
            "use_v1_for_quality_or_model_selection": False,
            "canonical_updates": 0,
            "new_v2_manifest_sha256": sha(target),
        },
        immutable=True,
    )
    folder, done = run_start(
        "sql-reference-quality-audit",
        {"v2": "status case correction + schema vocabulary", "preserve_memberships": True},
        {"v2_manifest_sha256": sha(target), "source_csv_sha256": sha(source)},
    )
    if not done:
        metric(
            folder,
            {
                "independently_verified_references": sum(v["n"] for v in manifests.values()),
                "canonical_updates": 0,
            },
        )
        finish(
            folder,
            {
                "status": "V2_REFERENCES_VERIFIED_V1_INVALIDATED",
                "changed_reference_answers": changed,
                "realized_families": {s: m["realized_families"] for s, m in manifests.items()},
            },
            [target, ROOT / "experiments/manifests/sql_weak_v1_invalidation.json"],
        )
    print(
        json.dumps(
            {
                "status": "V2_REFERENCES_VERIFIED",
                "changed_answers": changed,
                "realized_families": {s: m["realized_families"] for s, m in manifests.items()},
                "canonical_updates": 0,
            }
        )
    )


if __name__ == "__main__":
    main()

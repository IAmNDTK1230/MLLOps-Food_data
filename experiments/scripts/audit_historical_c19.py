"""Read-only semantic evidence audit, no canonical relabeling or service calls."""

import csv
import json

from experiments.scripts.common import CAMPAIGN, ROOT, identity, sha, write


def main():
    path = ROOT / "reports/ai_stress_tests/final_verified/raw/C19.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    result = saved["turns"][0]["result"]
    evidence = result["analysis"]["review_evidence"]
    ids = {r["review_id"] for r in evidence}
    snapshot = ROOT / "data/cloud_export/reviews_canonical.csv"
    matched = {}
    with snapshot.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row.get("review_id") in ids:
                matched[row["review_id"]] = {
                    k: row.get(k)
                    for k in [
                        "review_id",
                        "predicted_aspects",
                        "absa_predictions",
                        "overall_sentiment",
                        "relevance_label",
                    ]
                    if k in row
                }
    records = []
    for row in evidence:
        records.append(
            {
                "review_id": row["review_id"],
                "literal_content_sha256": identity(row["text"]),
                "semantic_observation": "Cancellation before receipt; does not describe food quality",
                "saved_canonical_model_fields": matched.get(row["review_id"]),
                "canonical_row_found_in_historical_snapshot": row["review_id"] in matched,
                "claim_food_quality_supported": False,
                "human_audit_scope": "Specific literal citation read during campaign, not a new corpus-wide human annotation benchmark",
            }
        )
    metrics = result["analysis"]["supporting_metrics"]
    delta = metrics[1]["delivered_revenue"] - metrics[0]["delivered_revenue"]
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_c19_readonly_audit.json",
        {
            "historical_raw_response_sha256": sha(path),
            "historical_csv_sha256": sha(snapshot),
            "live_api_rerun": False,
            "canonical_updates": 0,
            "scope": "Historical saved evidence only, not a fresh live database assertion",
            "cancellation_only_evidence_count": len(records),
            "revenue_delta_may_to_june_vnd": delta,
            "causal_food_quality_claim_supported": False,
            "status": "UNRESOLVED_SEMANTIC_EVIDENCE_MISMATCH",
            "evidence": records,
        },
        immutable=True,
    )
    print(
        json.dumps(
            {
                "historical_C19_evidence_rows": len(records),
                "found_in_historical_csv": len(matched),
                "revenue_delta_vnd": delta,
                "canonical_updates": 0,
                "semantic_status": "UNRESOLVED",
            }
        )
    )


if __name__ == "__main__":
    main()

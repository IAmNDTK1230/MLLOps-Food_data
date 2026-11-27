"""Record already-executed read-only audits from verified evidence, not fabricated reruns."""

import json

from experiments.scripts.common import ROOT, finish, metric, run_start, sha, write


def main():
    groups = [
        (
            "dataset-audit",
            "experiments/datasets/manifests/campaign_dataset_audit.json",
            lambda a: {
                "vlsp_rows": a["vlsp"]["rows"],
                "clean_dev_rows": a["vlsp"]["clean_dev_selection_rows"],
                "portable_rag_rows": a["rag"]["rows"],
                "portable_over_limit_128": a["rag"]["over_limit_documents"],
                "portable_discarded_tokens_128": a["rag"]["tokens_discarded"],
            },
        ),
        (
            "original-corpus-audit",
            "experiments/datasets/manifests/campaign_audit_extension.json",
            lambda a: {
                "original_rag_rows": a["original_rag"]["rows"],
                "original_over_limit_128": a["original_rag"]["over_limit_128"],
            },
        ),
        (
            "phobert-token-resource-audit",
            "experiments/manifests/phobert_token_resource_audit.json",
            lambda a: {
                "registered_parameters": a["architecture_registered_parameters"],
                "unused_pooler_parameters": a["unused_pooler_registered_parameters"],
                "test_over_limit_128": a["segmented_token_lengths"]["test"]["over_limit_128"],
                "test_over_limit_256": a["segmented_token_lengths"]["test"]["over_limit_256"],
            },
        ),
        (
            "cross-analysis-readonly-audit",
            "experiments/evaluations/defense_20261124_v1_c19_readonly_audit.json",
            lambda a: {
                "evidence_rows": a["cancellation_only_evidence_count"],
                "canonical_updates": a["canonical_updates"],
                "revenue_delta_vnd": a["revenue_delta_may_to_june_vnd"],
                "causal_food_claim_supported": a["causal_food_quality_claim_supported"],
            },
        ),
    ]
    receipts = []
    for group, name, extract in groups:
        path = ROOT / name
        if not path.exists():
            continue
        a = json.loads(path.read_text(encoding="utf-8"))
        measured = extract(a)
        folder, done = run_start(
            group,
            {
                "scope": "Backfill already executed read-only audit evidence; no model training or live-service rerun",
                "source_artifact": name,
            },
            {"evidence_sha256": sha(path)},
        )
        if not done:
            metric(folder, measured)
            finish(folder, measured, [path])
        receipts.append({"group": group, "run_id": folder.name, "source_artifact": name})
    write(ROOT / "experiments/manifests/audit_run_receipts.json", receipts)
    print(json.dumps({"actual_audit_evidence_runs": len(receipts)}))


if __name__ == "__main__":
    main()

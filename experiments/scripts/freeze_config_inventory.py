"""Readable post-run config inventories; immutable initial manifests remain authoritative."""

import json

from experiments.scripts.common import CAMPAIGN, ROOT, RUNS, write


def main():
    groups = {}
    for p in sorted(RUNS.glob("*/initial_manifest.json")):
        row = json.loads(p.read_text(encoding="utf-8"))
        final = p.parent / "final_manifest.json"
        groups.setdefault(row["group"], []).append(
            {
                "run_id": row["run_id"],
                "config": row["config"],
                "source_manifest": str(p.relative_to(ROOT)),
                "completed": final.exists(),
                "evidence_status": "INVALID_REFERENCE_SEMANTICS"
                if row["protocol"].get("dataset") == "sql_weak_v1"
                else "SEE_SCOPE_AND_GUARDS",
            }
        )
    shared = {
        "campaign": CAMPAIGN,
        "scope": "Readable post-run inventory, not a retrospective pre-registration; actual initial manifests are authoritative",
    }
    write(
        ROOT / "experiments/configs/baselines/campaign_grid.json",
        {**shared, "runs": groups.get("baseline-retraining", [])},
    )
    write(
        ROOT / "experiments/configs/qwen/weak_sql_qlora.json",
        {
            **shared,
            "runs": groups.get("qwen-qlora-sweep", []) + groups.get("qwen-qlora-final", []),
            "training_supervision": "WEAK_SYNTHETIC_VERIFIED_SQL_NOT_HUMAN_QA",
            "gpu_processes_sequential": True,
            "no_deployment": True,
        },
    )
    write(
        ROOT / "experiments/configs/retrieval/chunking_protocol.json",
        {
            **shared,
            "runs": groups.get("retrieval-chunking", []),
            "window_unit": "Content subword tokens; encoder128 includes2special tokens, so128-content windows may lose2tokens",
            "judgments": "36 aspect/polarity-derived template queries; same templates DEV/TEST, different review pools; not independent human QA",
            "engines": [
                "SQLite FTS5 unicode61",
                "exact normalized dense cosine",
                "weighted RRF selected on DEV",
            ],
            "production_indexes_modified": False,
        },
    )
    write(
        ROOT / "experiments/configs/rag/structured_proxy_protocol.json",
        {
            **shared,
            "runs": groups.get("rag-ablation", []),
            "query_ids": ["a4_p1", "a4_p2", "a5_p1", "a5_p2", "a11_p1", "a11_p2"],
            "conditions": [
                "direct",
                "bm25",
                "dense",
                "hybrid",
                "hybrid_gate",
                "hybrid_validator",
                "finetuned_hybrid_validator",
            ],
            "complete_reviews_only": True,
            "maximum_review_characters": 400,
            "maximum_context_reviews": 4,
            "maximum_new_tokens": 80,
            "semantic_answer_accuracy": "NOT_MEASURED_WITHOUT_INDEPENDENT_HUMAN_GOLD",
        },
    )
    print(
        json.dumps(
            {"config_groups": len(groups), "initial_manifests": sum(map(len, groups.values()))}
        )
    )


if __name__ == "__main__":
    main()

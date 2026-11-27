"""Annotate faulty-reference runs; never erase executed metrics or history."""

import json
import os

from experiments.scripts.common import ROOT, RUNS, sha, write
from scripts.wandb.log_campaign import settings


def main():
    import wandb

    assert settings() == "online"
    api = wandb.Api()
    count = 0
    old = ROOT / "experiments/evaluations/defense_20261124_v1_qwen_before_after.json"
    oldsha = sha(old)
    for p in RUNS.glob("*/initial_manifest.json"):
        initial = json.loads(p.read_text(encoding="utf-8"))
        protocol = initial["protocol"]
        affected = (
            protocol.get("dataset") == "sql_weak_v1" or protocol.get("pair_result_sha256") == oldsha
        )
        if not affected or not (p.parent / "wandb_logged.json").exists():
            continue
        receipt = p.parent / "wandb_v1_invalidated.json"
        if receipt.exists():
            continue
        run = api.run(
            os.environ["WANDB_ENTITY"]
            + "/"
            + os.environ.get("WANDB_PROJECT", "foody-intelligence-aip491")
            + "/"
            + p.parent.name
        )
        run.summary["evidence/status"] = "INVALID_REFERENCE_SEMANTICS_CASE_SENSITIVITY"
        run.summary["evidence/use_for_quality_or_model_selection"] = False
        run.summary["evidence/metrics_are_raw_agreement_with_faulty_references"] = True
        run.summary["evidence/correction"] = (
            "sql_weak_v2 with frozen memberships, corrected status predicates/schema and independent Python aggregate verification"
        )
        run.summary.update()
        write(
            receipt,
            {
                "status": "INVALID_REFERENCE_SEMANTICS_CASE_SENSITIVITY",
                "url": run.url,
                "metrics_preserved": True,
            },
            immutable=True,
        )
        count += 1
    print(json.dumps({"online_v1_runs_annotated_invalid": count, "raw_history_deleted": False}))


if __name__ == "__main__":
    main()

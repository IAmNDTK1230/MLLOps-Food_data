"""Backfill nested numeric metrics and disclose corrected runtime provenance."""

import json
import os

from experiments.scripts.common import ROOT, RUNS, sha, write
from scripts.wandb.log_campaign import settings
from scripts.wandb.representation import numeric_scalars as numeric


def main():
    import wandb

    assert settings() == "online", "Explicit online credentials required"
    api = wandb.Api()
    count = 0
    for final in sorted(RUNS.glob("*/final_manifest.json")):
        marker = final.parent / "wandb_logged.json"
        if not marker.exists():
            continue
        receipt = final.parent / "wandb_numeric_summary_v2.json"
        if receipt.exists():
            continue
        run = api.run(
            os.environ["WANDB_ENTITY"]
            + "/"
            + os.environ.get("WANDB_PROJECT", "foody-intelligence-aip491")
            + "/"
            + final.parent.name
        )
        result = json.loads(final.read_text(encoding="utf-8"))["results"]
        for key, value in numeric(result):
            run.summary["results/" + key] = value
        initial = json.loads((final.parent / "initial_manifest.json").read_text(encoding="utf-8"))
        if initial["group"].startswith(("phobert", "qwen")):
            run.summary["provenance/actual_imported_torch"] = "2.9.1+cu126"
            run.summary["provenance/actual_cuda_runtime"] = "12.6"
            run.summary["provenance/runtime_evidence_sha256"] = sha(
                ROOT / "logs/defense_gpu_runtime_smoke.log"
            )
            run.summary["provenance/distribution_metadata_is_not_runtime_proof"] = True
        run.summary.update()
        write(
            receipt,
            {
                "numeric_metrics_backfilled": True,
                "url": run.url,
                "runtime_metadata_correction_disclosed": initial["group"].startswith(
                    ("phobert", "qwen")
                ),
            },
            immutable=True,
        )
        count += 1
    print(json.dumps({"server_run_summaries_updated": count, "raw_data_uploaded": False}))


if __name__ == "__main__":
    main()

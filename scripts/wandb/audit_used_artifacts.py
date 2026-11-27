"""Supplementary read-only used-artifact inventory; preserves original snapshots."""

import collections
import json
import os

from experiments.scripts.common import ROOT, write
from scripts.wandb.log_campaign import settings


def main():
    import wandb

    assert settings() == "online"
    api = wandb.Api(timeout=25)
    out = ROOT / "reports/defense/wandb_cleanup_evidence"
    original = json.loads((out / "remote_runs_before.json").read_text())
    ids = {x["id"] for x in original}
    rows = []
    for run in api.runs(
        os.environ["WANDB_ENTITY"] + "/" + os.environ["WANDB_PROJECT"], per_page=100
    ):
        if run.id not in ids:
            continue
        refs = [{"name": a.name, "type": a.type, "digest": a.digest} for a in run.used_artifacts()]
        rows.append({"run_id": run.id, "used_artifact_references": refs})
    assert len(rows) == 63
    write(out / "used_artifact_references.json", rows)
    print(
        json.dumps(
            {
                "runs": len(rows),
                "used_artifact_references": sum(len(x["used_artifact_references"]) for x in rows),
                "logged_artifact_references": sum(len(x["artifact_references"]) for x in original),
                "logged_types": dict(
                    collections.Counter(
                        a.get("type") for r in original for a in r["artifact_references"]
                    )
                ),
            }
        )
    )


if __name__ == "__main__":
    main()

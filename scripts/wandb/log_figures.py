"""Refresh figures on an existing derived-report run; no experiment creation."""

import argparse
import json
import os

from experiments.scripts.common import ROOT, sha, write
from scripts.wandb.log_campaign import settings


def main():
    import wandb

    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--manifest", default="reports/defense/figures/figure_manifest.json")
    a = p.parse_args()
    assert settings() == "online", "Existing online report run required"
    existing = wandb.Api().run(
        os.environ["WANDB_ENTITY"] + "/" + os.environ["WANDB_PROJECT"] + "/" + a.run_id
    )
    assert existing.job_type == "derived-report", (
        "Only explicitly derived report runs may receive these figures"
    )
    manifest = (ROOT / a.manifest).resolve()
    assert manifest.is_relative_to(ROOT.resolve())
    figures = json.loads(manifest.read_text(encoding="utf-8"))
    digest = sha(manifest)
    receipt = (
        ROOT / "reports/defense/wandb_cleanup_evidence" / ("figure_refresh_" + a.run_id + ".json")
    )
    if receipt.exists() and json.loads(receipt.read_text())["manifest_sha256"] == digest:
        print(json.dumps({"already_logged": a.run_id}))
        return
    payload = {}
    for r in figures:
        path = (ROOT / r["png"]).resolve()
        assert (
            path.is_relative_to(ROOT.resolve())
            and path.suffix == ".png"
            and sha(path) == r["png_sha256"]
        )
        caption = " | ".join(
            [
                r["dataset"],
                r["split"],
                "n=" + str(r["n"]),
                r["metric_definition"],
                "Sources: " + ",".join(r["source_run_ids"]),
                r["limitations"],
            ]
        )
        payload["defense/figures/" + r["id"]] = wandb.Image(str(path), caption=caption)
    os.environ.update(
        WANDB_DIR=str(ROOT / "reports/defense/wandb_cleanup_evidence/sdk_logs"),
        WANDB_DISABLE_CODE="true",
        WANDB_CONSOLE="off",
    )
    run = wandb.init(
        entity=os.environ["WANDB_ENTITY"],
        project=os.environ["WANDB_PROJECT"],
        id=a.run_id,
        resume="must",
        settings=wandb.Settings(console="off", disable_git=True, save_code=False),
    )
    run.log(payload)
    run.finish()
    write(
        receipt,
        {
            "run_id": a.run_id,
            "manifest_sha256": digest,
            "figures_uploaded": len(figures),
            "new_experiments": 0,
        },
    )


if __name__ == "__main__":
    main()

"""Explicit authorized sync of metrics-only offline runs; no secret-bearing output."""

import json
import os
import re
import subprocess
import sys

from experiments.scripts.common import ROOT, RUNS, write
from scripts.wandb.log_campaign import settings


def main():
    assert settings() == "online" and os.getenv("WANDB_API_KEY") and os.getenv("WANDB_ENTITY"), (
        "Online W&B key/entity required in private config"
    )
    links = []
    for marker in sorted(RUNS.glob("*/wandb_logged.json")):
        item = json.loads(marker.read_text(encoding="utf-8"))
        if item["mode"] == "online":
            links.append(item)
            continue
        path = ROOT / item["offline_directory"]
        assert path.resolve().is_relative_to(RUNS)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "wandb",
                "sync",
                "--yes",
                "--entity",
                os.environ["WANDB_ENTITY"],
                "--project",
                os.getenv("WANDB_PROJECT", "foody-intelligence-aip491"),
                str(path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode:
            write(
                marker.parent / "wandb_sync_failure.json",
                {
                    "status": "FAILED",
                    "exit_code": result.returncode,
                    "details": "W&B sync failed; raw SDK output suppressed to protect credentials",
                },
            )
            raise RuntimeError("W&B sync failed; credentials were not printed")
        _urls = re.findall(
            r"https://wandb\.ai/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/runs/[A-Za-z0-9_-]+",
            result.stdout + result.stderr,
        )
        import wandb

        try:
            confirmed = wandb.Api().run(
                os.environ["WANDB_ENTITY"]
                + "/"
                + os.getenv("WANDB_PROJECT", "foody-intelligence-aip491")
                + "/"
                + item["run_id"]
            )
        except Exception as error:
            write(
                marker.parent / "wandb_sync_failure.json",
                {
                    "status": "FAILED",
                    "error_type": type(error).__name__,
                    "details": "Could not verify server run after sync; private SDK output suppressed",
                },
            )
            raise RuntimeError(
                "W&B server confirmation failed; no successful upload is claimed"
            ) from None
        item.update(mode="online", online_url=confirmed.url, synced_from_offline=True)
        write(marker, item)
        links.append(item)
        print(json.dumps({"synced_run_id": item["run_id"], "url": item["online_url"]}), flush=True)
    write(ROOT / "experiments/manifests/wandb_runs.json", links)
    text = [
        "# Actual W&B runs",
        "",
        "Only safe configurations/metrics uploaded; no raw reviews, datasets, secrets or checkpoint binaries.",
        "",
        "| Run ID | Status | Confirmed run URL |",
        "|---|---|---|",
    ]
    for item in links:
        text.append(
            "| "
            + item["run_id"]
            + " | "
            + item["mode"]
            + " | "
            + (item["online_url"] or "OFFLINE")
            + " |"
        )
    (ROOT / "reports/defense/WANDB_RUN_LINKS.md").write_text(
        "\n".join(text) + "\n", encoding="utf-8"
    )
    print(json.dumps({"actual_synced_or_online_runs": len(links)}))


if __name__ == "__main__":
    main()

"""Log only safe local research evidence; never upload datasets or checkpoints."""

import argparse
import json
import os
from pathlib import Path

from experiments.scripts.common import ROOT, RUNS, write


def settings():
    for path in [ROOT / ".env.wandb", ROOT / "logs/.env.wandb"]:
        if path.exists():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if "=" not in line or line.lstrip().startswith("#"):
                    continue
                k, v = line.split("=", 1)
                if k in {"WANDB_API_KEY", "WANDB_ENTITY", "WANDB_PROJECT", "WANDB_MODE"}:
                    os.environ[k] = v.strip().strip('"').strip("'")
    mode = os.getenv("WANDB_MODE", "offline")
    if mode == "online" and not (os.getenv("WANDB_API_KEY") and os.getenv("WANDB_ENTITY")):
        mode = "offline"
    return mode


def main():
    import wandb

    from scripts.wandb.representation import log_final_representation, log_training_history

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--include-new-experiments",
        action="store_true",
        help="Use only when logging newly authorized actual experiment runs; default updates existing run IDs only",
    )
    args = parser.parse_args()
    mode = settings()
    existing_ids = (
        {
            r.id
            for r in wandb.Api().runs(
                os.environ["WANDB_ENTITY"]
                + "/"
                + os.environ.get("WANDB_PROJECT", "foody-intelligence-aip491")
            )
        }
        if mode == "online"
        else set()
    )
    os.environ.update(
        WANDB_DIR=str(RUNS / "wandb"),
        WANDB_DISABLE_CODE="true",
        WANDB_CONSOLE="off",
        WANDB_SILENT="true",
    )
    RUNS.joinpath("wandb").mkdir(parents=True, exist_ok=True)
    links = []
    for final in sorted(RUNS.glob("*/final_manifest.json")):
        folder = final.parent
        marker = folder / "wandb_logged.json"
        if marker.exists():
            links.append(json.loads(marker.read_text(encoding="utf-8")))
            continue
        if (
            mode == "online"
            and folder.name not in existing_ids
            and not args.include_new_experiments
        ):
            continue
        initial = json.loads((folder / "initial_manifest.json").read_text(encoding="utf-8"))
        completed = json.loads(final.read_text(encoding="utf-8"))
        config = {
            k: initial[k]
            for k in [
                "run_id",
                "group",
                "campaign",
                "config",
                "protocol",
                "software",
                "code_hashes",
                "git_commit",
                "dirty_tree_status",
            ]
        }
        config["backfilled_from_local_evidence"] = True
        config["source_experiment_timestamp_utc"] = initial["timestamp_utc"]
        options = {"console": "off", "disable_git": True, "save_code": False}
        fields = getattr(wandb.Settings, "model_fields", {})
        for name in ["x_disable_meta", "x_disable_stats"]:
            if name in fields:
                options[name] = True
        run = wandb.init(
            project=os.getenv("WANDB_PROJECT", "foody-intelligence-aip491"),
            entity=os.getenv("WANDB_ENTITY") or None,
            mode=mode,
            id=folder.name,
            resume=("must" if folder.name in existing_ids else "never"),
            name=folder.name,
            group=initial["group"],
            config=config,
            settings=wandb.Settings(**options),
        )
        history = folder / "metrics.jsonl"
        rows = (
            [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()]
            if history.exists()
            else []
        )
        logged_events = (
            0 if folder.name in existing_ids else log_training_history(run, rows, initial["group"])
        )
        run.summary["logging/existing_history_preserved"] = folder.name in existing_ids
        run.summary["logging/real_training_events"] = logged_events
        log_final_representation(run, completed["results"], wandb)
        if (
            initial["protocol"].get("dataset") == "sql_weak_v1"
            and (ROOT / "experiments/manifests/sql_weak_v1_invalidation.json").exists()
        ):
            run.summary["evidence/status"] = "INVALID_REFERENCE_SEMANTICS_CASE_SENSITIVITY"
            run.summary["evidence/use_for_quality_or_model_selection"] = False
        item = {
            "run_id": folder.name,
            "mode": mode,
            "project": os.getenv("WANDB_PROJECT", "foody-intelligence-aip491"),
            "online_url": run.url if mode == "online" else None,
            "offline_directory": str(Path(run.dir).parent.relative_to(ROOT)),
            "backfill_not_retraining": True,
        }
        run.finish()
        write(marker, item, immutable=True)
        links.append(item)
    write(ROOT / "experiments/manifests/wandb_runs.json", links)
    lines = [
        "# W&B runs",
        "",
        f"Logging mode: {mode}. No raw datasets, customer reviews, credentials or model weights uploaded.",
        "",
        "Offline runs have no online project/run URL until explicitly synchronized with an authorized key/entity.",
        "",
        "| Run ID | Mode | Link or local run directory |",
        "|---|---|---|",
    ]
    for item in links:
        lines.append(
            "| "
            + item["run_id"]
            + " | "
            + item["mode"]
            + " | "
            + (item["online_url"] or item["offline_directory"])
            + " |"
        )
    (ROOT / "reports/defense/WANDB_RUN_LINKS.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(json.dumps({"actual_runs_logged": len(links), "mode": mode, "raw_data_uploaded": False}))


if __name__ == "__main__":
    main()

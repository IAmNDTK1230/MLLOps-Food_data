"""Read-only remote/local evidence inventory. Never train, infer or rebuild indexes."""

import collections
import json
import os

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    ROOT,
    RUNS,
    csv_write,
    write,
)
from experiments.scripts.common import sha as sha
from scripts.wandb.log_campaign import settings

OUT = ROOT / "reports/defense/wandb_cleanup_evidence"


def safe(value):
    if isinstance(value, dict):
        return {
            k: (
                "[REDACTED]"
                if any(x in k.lower() for x in ["api_key", "password", "secret", "access_token"])
                else safe(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [safe(v) for v in value]
    if isinstance(value, str) and os.environ.get("WANDB_API_KEY"):
        return value.replace(os.environ["WANDB_API_KEY"], "[REDACTED]")
    return value


def main():
    import wandb
    from wandb_workspaces.workspaces.internal import execute_graphql

    assert not (OUT / "remote_runs_before.json").exists(), (
        "Original audit already exists; preserve the before snapshot. Use a separately named read-only follow-up audit."
    )
    assert settings() == "online"
    api = wandb.Api(timeout=25)
    entity = os.environ["WANDB_ENTITY"]
    project = os.environ["WANDB_PROJECT"]
    OUT.mkdir(parents=True, exist_ok=True)
    remote = []
    classification = []
    runs = list(api.runs(entity + "/" + project, per_page=100))
    local_ids = set()
    for run in runs:
        print(json.dumps({"auditing_run": run.id}), flush=True)
        last = run.lastHistoryStep
        assert last < 10000, "History exceeds full-history request bound"
        history = run.history(samples=10000, pandas=False)
        summary = dict(run.summary)
        config = dict(run.config)
        hist_counts = collections.Counter(
            k for row in history for k, v in row.items() if v is not None and not k.startswith("_")
        )
        summary_numeric = [
            k
            for k, v in summary.items()
            if isinstance(v, (float, int, bool)) and not k.startswith("_")
        ]
        only = sorted(set(summary_numeric) - set(hist_counts))
        initial = RUNS / run.id / "initial_manifest.json"
        final = RUNS / run.id / "final_manifest.json"
        local_ids.add(run.id)
        ini = json.loads(initial.read_text(encoding="utf-8")) if initial.exists() else {}
        fin = json.loads(final.read_text(encoding="utf-8")) if final.exists() else {}
        protocol = ini.get("protocol", config.get("protocol", {}))
        group = run.group or ini.get("group", "")
        dataset = protocol.get("dataset", "")
        invalid = dataset == "sql_weak_v1" or (group == "text-to-sql" and dataset != "sql_weak_v2")
        category = (
            "TRAINING"
            if group in ["phobert-final", "qwen-qlora-final"]
            else "VALIDATION_TRIAL"
            if group == "phobert-hyperparameter-search" or group == "qwen-qlora-sweep"
            else "TRAINING"
            if group == "baseline-retraining" and "n_test" in fin.get("results", {})
            else "VALIDATION_TRIAL"
            if group == "baseline-retraining"
            else "HISTORICAL_IMPORT_OR_AUDIT"
            if "audit" in group
            else "EVALUATION_OR_ANALYSIS"
        )
        status = (
            "INVALID FOR QUALITY CLAIMS"
            if invalid
            else "COMPLETED"
            if final.exists() and run.state == "finished"
            else "INCOMPLETE"
        )
        refs = []
        try:
            refs = [
                {"name": a.name, "type": a.type, "digest": a.digest} for a in run.logged_artifacts()
            ]
        except Exception as e:
            refs = [{"inventory_error_type": type(e).__name__}]
        snapshot = safe(
            {
                "id": run.id,
                "name": run.name,
                "url": run.url,
                "state": run.state,
                "group": group,
                "tags": list(run.tags),
                "config": config,
                "summary": summary,
                "history": history,
                "artifact_references": refs,
                "last_history_step": last,
                "history_read_method": "sampledHistory request10000; total source steps below bound",
            }
        )
        remote.append(snapshot)
        classification.append(
            {
                "run_id": run.id,
                "location": "ONLINE",
                "url": run.url,
                "group": group,
                "category": category,
                "state": run.state,
                "evidence_status": status,
                "dataset": dataset,
                "history_rows": len(history),
                "real_multi_point_history_keys": ";".join(
                    sorted(k for k, v in hist_counts.items() if v > 1)
                ),
                "summary_only_numeric_count": len(only),
                "individual_matrix_cell_summary_keys": sum(
                    "confusion" in k.lower() and k.split("/")[-1].isdigit() for k in summary_numeric
                ),
                "local_final_manifest": str(final.relative_to(ROOT)) if final.exists() else "",
                "artifact_reference_count": len(refs),
                "note": "Imported/backfilled local evidence; finished SDK state alone is not acceptance",
            }
        )
    for initial in sorted(RUNS.glob("*/initial_manifest.json")):
        if initial.parent.name in local_ids:
            continue
        ini = json.loads(initial.read_text(encoding="utf-8"))
        final = initial.parent / "final_manifest.json"
        group = ini["group"]
        dataset = ini["protocol"].get("dataset", "")
        status = (
            "INVALID FOR QUALITY CLAIMS"
            if dataset == "sql_weak_v1"
            else "INCOMPLETE / NOT ONLINE ACCEPTED"
            if group in ["qwen-before-after", "rag-ablation"]
            else "LOCAL EXECUTION COMPLETE / NOT ONLINE"
            if final.exists()
            else "INCOMPLETE"
        )
        classification.append(
            {
                "run_id": initial.parent.name,
                "location": "LOCAL_ONLY",
                "url": "",
                "group": group,
                "category": "LOCAL_EVIDENCE_NOT_IMPORTED",
                "state": "local_final_present" if final.exists() else "unfinished",
                "evidence_status": status,
                "dataset": dataset,
                "history_rows": 0,
                "real_multi_point_history_keys": "",
                "summary_only_numeric_count": 0,
                "individual_matrix_cell_summary_keys": 0,
                "local_final_manifest": str(final.relative_to(ROOT)) if final.exists() else "",
                "artifact_reference_count": 0,
                "note": "Local final file may exist; not promoted to W&B PASS. Check completeness/validation separately.",
            }
        )
    query = 'query($entityName:String,$name:String){project(name:$name,entityName:$entityName){allViews(viewType:"project-view"){edges{node{id name displayName spec}}}}}'
    try:
        views = execute_graphql(api, query, {"entityName": entity, "name": project})
    except Exception as e:
        views = {"audit_error_type": type(e).__name__, "message": str(e)[:180]}
    write(OUT / "remote_runs_before.json", remote)
    write(OUT / "workspace_views_before.json", views)
    csv_write(ROOT / "WANDB_RUN_CLASSIFICATION.csv", classification)
    write(
        OUT / "audit_summary.json",
        {
            "entity": entity,
            "project": project,
            "online_runs": len(remote),
            "local_only_rows": len(classification) - len(remote),
            "online_groups": dict(collections.Counter(r["group"] for r in remote)),
            "statuses": dict(collections.Counter(r["evidence_status"] for r in classification)),
            "summary_only_numeric_total": sum(
                r["summary_only_numeric_count"] for r in classification
            ),
            "matrix_cell_summary_key_total": sum(
                r["individual_matrix_cell_summary_keys"] for r in classification
            ),
            "history_policy": "Preserve original histories; never invent time series from final summaries",
            "no_training_or_inference_started": True,
        },
    )
    print(
        json.dumps(
            {
                "online_runs": len(remote),
                "classification_rows": len(classification),
                "online_groups": dict(collections.Counter(r["group"] for r in remote)),
                "workspace_inventory_ok": "audit_error_type" not in views,
            }
        )
    )


if __name__ == "__main__":
    main()

"""One derived-report run; update presentation only. No experiment/model execution."""

import json
import os

from experiments.scripts.common import ROOT, sha, write
from scripts.wandb.log_campaign import settings
from scripts.wandb.presentation_identity import (
    PRESENTATION_DISPLAY_NAME,
    REPORT_TITLE,
    WORKSPACE_TITLE,
    presentation_run_name,
)

OUT = ROOT / "reports/defense/wandb_cleanup_evidence"
FIG = ROOT / "reports/defense/figures"
_identity_path = OUT / "presentation_receipt.json"
_identity = (
    json.loads(_identity_path.read_text(encoding="utf-8")) if _identity_path.exists() else {}
)
ID = _identity.get("derived_run_id", presentation_run_name())
DISPLAY_NAME = _identity.get(
    "derived_run_display_name", PRESENTATION_DISPLAY_NAME if _identity else ID
)
SECTIONS = [
    ("Model Comparison", "model_comparison"),
    ("PhoBERT Training and Hyperparameter Selection", "phobert_selection"),
    ("Qwen Base/Instruct/QLoRA Comparison", "qwen_validation"),
    ("Retrieval and Chunking", "retrieval"),
    ("RAG and SQL Evaluation", "qwen_test"),
    ("System Performance and MLOps", "system"),
]
NOTES = {
    "Model Comparison": "VLSP2018 Restaurant, fixed TEST: 500 reviews. LR/SVM: three seeds each; PhoBERT: two seeds. Slot micro-F1 includes absent aspects; mentioned-pair F1 does "
    "not. Repeated seeds do not create independent test examples.",
    "PhoBERT Training and Hyperparameter Selection": "Observed epochs and DEV trials only. TRAIN: 2,961; clean DEV: 1,252; TEST: 500. Hyperparameters were selected using DEV. Do not "
    "select or promote the best TEST seed.",
    "Qwen Base/Instruct/QLoRA Comparison": "SQL-v1 is INVALID FOR QUALITY CLAIMS. SQL-v2 validation uses weak authored SQL with corrected status semantics, not independent human QA. "
    "Pretrained-base, few-shot and RAG acceptance remains INCOMPLETE. A finished SDK status is not a scientific PASS. Alpha equals twice the "
    "rank; this is not an independent alpha sweep.",
    "Retrieval and Chunking": "36 aspect-derived query templates over 500 TEST reviews. This is not full-corpus Foody recall or independent human query judgment. The actual "
    "embedding limit is 128 tokens, including two special tokens; longer chunks are truncated. The observed confidence intervals do not establish hybrid "
    "superiority.",
    "RAG and SQL Evaluation": "Corrected SQL-v2 execution equality: untuned 0/24; QLoRA seed 42: 0/24; seed 123: 0/24. The corrective TEST has two realized families and a 96-token "
    "output budget. Read-only diagnostics found 12 untuned results matching only after output-case normalization; strict official scores remain unchanged. "
    "Neither adapter has a case/permutation-only match. No QLoRA improvement claim is supported. Historical Sales 25/25 and Cross 24/25 are functional "
    "application/fallback results on different cohorts, not raw LLM accuracy or a new live test. C19 remains unresolved.",
    "System Performance and MLOps": "Observed model-only timing: CPU linear models versus GPU neural models. These measurements exclude segmentation, network, SQL and cleanup time. "
    "No live service SLO, clean-machine, full-cloud or Colab acceptance was executed during cleanup. No new training, inference, sweep or retrieval "
    "indexing was started.",
}


def main():
    import wandb
    import wandb_workspaces.reports.v2 as wr
    import wandb_workspaces.workspaces as ws

    assert settings() == "online"
    entity = os.environ["WANDB_ENTITY"]
    project = os.environ["WANDB_PROJECT"]
    api = wandb.Api(timeout=30)
    figures = json.loads((FIG / "figure_manifest.json").read_text(encoding="utf-8"))
    tables = json.loads((FIG / "comparison_tables.json").read_text(encoding="utf-8"))
    before = json.loads((OUT / "remote_runs_before.json").read_text(encoding="utf-8"))
    before_ids = {r["id"] for r in before}
    receipt_path = OUT / "presentation_receipt.json"
    receipt = (
        json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt_path.exists()
        else {
            "derived_run_id": ID,
            "original_online_runs": len(before),
            "original_run_ids": sorted(before_ids),
        }
    )
    current_ids = {r.id for r in api.runs(entity + "/" + project, per_page=100)}
    assert current_ids - before_ids <= set([ID]), (
        "Unexpected new runs; inspect before modifying presentation"
    )
    if not receipt.get("media_uploaded"):
        os.environ.update(
            WANDB_CONSOLE="off",
            WANDB_SILENT="true",
            WANDB_DISABLE_CODE="true",
            WANDB_DIR=str(OUT / "sdk_logs"),
        )
        options = {"console": "off", "disable_git": True, "save_code": False}
        for key in ["x_disable_meta", "x_disable_stats"]:
            if key in wandb.Settings.model_fields:
                options[key] = True
        run = wandb.init(
            entity=entity,
            project=project,
            id=ID,
            name=DISPLAY_NAME,
            resume="must" if ID in current_ids else "never",
            group="foody-presentation",
            job_type="derived-report",
            tags=["derived-report", "no-new-experiments", "foody-intelligence"],
            config={
                "purpose": "Curated existing evidence; not training or inference",
                "source_online_run_count": len(before),
                "source_figure_manifest_sha256": sha(FIG / "figure_manifest.json"),
                "v1_invalid_for_quality_claims": True,
                "do_not_interpret_as_independent_human_QA": True,
            },
            settings=wandb.Settings(**options),
        )
        payload = {}
        for row in figures:
            caption = " | ".join(
                [
                    row["dataset"],
                    row["split"],
                    "n=" + str(row["n"]),
                    row["metric_definition"],
                    "Sources: " + ",".join(row["source_run_ids"]),
                    row["limitations"],
                ]
            )
            payload["defense/figures/" + row["id"]] = wandb.Image(
                str(ROOT / row["png"]), caption=caption
            )
        for name, rows in tables.items():
            columns = list(dict.fromkeys(k for row in rows for k in row))
            payload["defense/tables/" + name] = wandb.Table(
                columns=columns, data=[[row.get(c) for c in columns] for row in rows]
            )
        run.log(payload)  # media/tables only: no scalar is turned into a fake curve.
        run.summary["presentation/purpose"] = "DERIVED REPORT ONLY - no new experiment"
        run.summary["presentation/original_runs"] = len(before)
        run.summary["presentation/figure_count"] = len(figures)
        run.summary["presentation/table_count"] = len(tables)
        run.finish()
        receipt.update(
            media_uploaded=True, derived_run_url=api.run(entity + "/" + project + "/" + ID).url
        )
        write(receipt_path, receipt)
    # Add transparent status tags; keep every original run and numeric result.
    changed = []
    for item in before:
        if item["config"].get("protocol", {}).get("dataset") != "sql_weak_v1":
            continue
        run = api.run(entity + "/" + project + "/" + item["id"])
        old_tags = list(item["tags"])
        run.tags = sorted(set(run.tags) | {"INVALID_FOR_QUALITY_CLAIMS", "sql-v1-invalid"})
        run.summary["evidence/status"] = (
            "INVALID FOR QUALITY CLAIMS - v1 status-case reference error"
        )
        run.summary["evidence/use_for_quality_or_model_selection"] = False
        run.update()
        run.summary.update()
        changed.append({"run_id": run.id, "original_tags": old_tags, "new_tags": list(run.tags)})
    write(OUT / "v1_annotation_receipt.json", changed)

    def panels_for(section, table):
        panels = []
        y = 0
        for row in figures:
            if row["section"] == section:
                panels.append(
                    wr.MediaBrowser(
                        title=row["title"],
                        media_keys=["defense/figures/" + row["id"]],
                        num_columns=1,
                        mode="gallery",
                        gallery_axis="run",
                        layout=wr.Layout(x=0, y=y, w=24, h=10),
                    )
                )
                y += 10
        panels.append(
            wr.WeavePanelSummaryTable(
                table_name="defense/tables/" + table, layout=wr.Layout(x=0, y=y, w=24, h=8)
            )
        )
        return panels

    sections = [
        ws.Section(name=name, panels=panels_for(name, table), is_open=True)
        for name, table in SECTIONS
    ]
    workspace = ws.Workspace(
        entity=entity,
        project=project,
        name=WORKSPACE_TITLE,
        sections=sections,
        auto_generate_panels=False,
        runset_settings=ws.RunsetSettings(
            filters=f"ID == '{ID}'", pinned_columns=["Name", "State"]
        ),
    )
    original_views = json.loads((OUT / "workspace_views_before.json").read_text(encoding="utf-8"))[
        "project"
    ]["allViews"]["edges"]
    assert len(original_views) == 1, "Choose the intended presentation view explicitly"
    node = original_views[0]["node"]
    object.__setattr__(workspace, "_internal_id", node["id"])
    object.__setattr__(workspace, "_internal_name", node["name"])
    workspace.save()
    project_url = receipt["derived_run_url"].rsplit("/runs/", 1)[0]
    receipt["workspace_url"] = project_url + "?" + workspace.url.split("?", 1)[1]
    write(receipt_path, receipt)
    blocks = [
        wr.H1(REPORT_TITLE),
        wr.P(
            "Presentation cleanup on 2026-11-25. All 63 original runs are preserved. One explicitly derived-report run stores cross-run tables and figures; no new ML experiments. Final summary scalars are not time series. SQL-v1 quality claims are invalid. Corrected SQL-v2 execution equality is 0/24 for the untuned model and both adapters; incomplete evaluations are not PASS."
        ),
    ]
    for name, table in SECTIONS:
        blocks.extend(
            [
                wr.H1(name),
                wr.P(NOTES[name]),
                wr.PanelGrid(
                    runsets=[
                        wr.Runset(
                            entity=entity,
                            project=project,
                            name="Curated evidence only",
                            filters=f"ID == '{ID}'",
                        )
                    ],
                    panels=panels_for(name, table),
                ),
            ]
        )
    if receipt.get("report_url"):
        report = wr.Report.from_url(
            "https://wandb.ai/"
            + entity
            + "/"
            + project
            + "/reports/"
            + receipt["report_url"].replace(chr(92), "/").rsplit("/reports/", 1)[1]
        )
        report.blocks = blocks
    else:
        report = wr.Report(
            entity=entity,
            project=project,
            title=REPORT_TITLE,
            description="Six curated sections; existing evidence only; v1 invalidation and negative v2 result preserved.",
            blocks=blocks,
            width="fluid",
        )
    report.title = REPORT_TITLE
    report.save()
    receipt.update(
        report_url=project_url
        + "/reports/"
        + report.url.replace(chr(92), "/").rsplit("/reports/", 1)[1],
        sections=[s[0] for s in SECTIONS],
        panel_count=sum(len(s.panels) for s in sections),
        table_count=len(tables),
        figure_count=len(figures),
    )
    write(receipt_path, receipt)
    # Verify saved bindings, files, manual mode and preservation of run identities.
    saved_run = api.run(entity + "/" + project + "/" + ID)
    summary = dict(saved_run.summary)
    verification = []
    for row in figures:
        key = "defense/figures/" + row["id"]
        value = dict(summary.get(key) or {})
        assert value.get("_type") == "image-file"
        file = saved_run.file(value["path"])
        assert file.size > 0
        verification.append(
            {
                "panel_key": key,
                "type": "image",
                "bytes": file.size,
                "source_sha256": row["png_sha256"],
                "status": "PASS",
            }
        )
    for name, rows in tables.items():
        key = "defense/tables/" + name
        value = dict(summary.get(key) or {})
        assert value.get("_type") == "table-file"
        assert value.get("nrows") == len(rows) and value.get("nrows") > 0
        verification.append(
            {"panel_key": key, "type": "table", "rows": len(rows), "status": "PASS"}
        )
    final_ids = {r.id for r in api.runs(entity + "/" + project, per_page=100)}
    assert final_ids == before_ids | {ID}, "Unexpected run additions/deletions"
    from wandb_workspaces.workspaces.internal import execute_graphql

    query = 'query($entityName:String,$name:String){project(name:$name,entityName:$entityName){allViews(viewType:"project-view"){edges{node{id name displayName spec}}}}}'
    saved_views = execute_graphql(api, query, {"entityName": entity, "name": project})
    saved_node = next(
        e["node"]
        for e in saved_views["project"]["allViews"]["edges"]
        if e["node"]["id"] == node["id"]
    )
    spec = saved_node["spec"]
    spec = json.loads(spec) if isinstance(spec, str) else spec
    section = spec["section"]
    settings_block = section.get("workspaceSettings", section.get("settings", {}))
    assert settings_block["shouldAutoGeneratePanels"] is False
    # Source numeric summaries must remain exactly as audited; annotations/media are additive.
    numeric_changes = []
    for original in before:
        current = dict(api.run(entity + "/" + project + "/" + original["id"]).summary)
        for key, value in original["summary"].items():
            if (
                isinstance(value, (int, float, bool))
                and not key.startswith("_")
                and current.get(key) != value
            ):
                numeric_changes.append({"run_id": original["id"], "key": key})
    assert not numeric_changes, "Original numeric results changed"
    write(OUT / "workspace_presentation_saved.json", spec)
    write(
        OUT / "panel_binding_verification.json",
        {
            "status": "PASS",
            "panels": verification,
            "panel_count": len(verification),
            "six_sections": True,
            "automatic_panels": False,
            "original_runs_preserved": len(before_ids),
            "original_numeric_summary_changes": numeric_changes,
            "final_online_runs": len(final_ids),
            "new_experiments": 0,
            "new_derived_report_runs": 1,
            "visual_UI_verification": "BLOCKED: verification browser is unauthenticated; report remains private",
        },
    )
    print(
        json.dumps(
            {
                "report_url": receipt["report_url"],
                "workspace_url": receipt["workspace_url"],
                "verified_panels": len(verification),
                "online_runs": len(final_ids),
                "new_experiments": 0,
            }
        )
    )


if __name__ == "__main__":
    main()

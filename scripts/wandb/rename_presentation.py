"""Rename existing W&B presentation metadata only; preserve all evidence byte digests."""

import copy
import hashlib
import json
import os
import re

from experiments.scripts.common import ROOT, sha, write
from scripts.wandb.log_campaign import settings
from scripts.wandb.presentation_identity import (
    PRESENTATION_DISPLAY_NAME,
    PROJECT_SLUG,
    REPORT_TITLE,
    WORKSPACE_TITLE,
)

OUT = ROOT / "reports/defense/wandb_cleanup_evidence"


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=dict
        ).encode()
    ).hexdigest()


def snapshot(api, entity, project):
    from wandb_workspaces.workspaces.internal import execute_graphql

    api.flush()  # Public API caches runs; both sides must be fresh server reads.
    runs = list(api.runs(entity + "/" + project, per_page=100))
    assert len(runs) == 64, "Unexpected run count; stop before renaming"
    rows = {}
    for run in runs:
        # A displayName-only mutation must not alter any of these fields.
        rows[run.id] = {
            "name": run.name,
            "config_sha256": digest(run.config),
            "summary_sha256": digest(dict(run.summary)),
            "group": run.group,
            "tags": list(run.tags),
            "state": run.state,
            "notes": run.notes,
            "description": run.description,
        }
    ids = sorted(rows)
    for start in range(0, len(ids), 16):
        chunk = ids[start : start + 16]
        fields = " ".join(
            f"r{i}:run(name:{json.dumps(rid)}){{history(samples:10000) historyKeys}}"
            for i, rid in enumerate(chunk)
        )
        query = (
            "query($entity:String!,$project:String!){project(name:$project,entityName:$entity){"
            + fields
            + "}}"
        )
        response = execute_graphql(api, query, {"entity": entity, "project": project})["project"]
        for i, rid in enumerate(chunk):
            source = response[f"r{i}"]
            last = (source["historyKeys"] or {}).get("lastStep", -1)
            assert last < 10000
            history = [json.loads(x) if isinstance(x, str) else x for x in source["history"]]
            rows[rid].update(
                history_sha256=digest(history),
                history_rows=len(history),
                history_keys_sha256=digest(source["historyKeys"]),
            )
    for i, run in enumerate(runs):
        refs = {}
        for kind, iterator in [("logged", run.logged_artifacts()), ("used", run.used_artifacts())]:
            refs[kind] = sorted(
                [{"name": a.name, "type": a.type, "digest": a.digest} for a in iterator],
                key=lambda x: (x["name"], x["digest"]),
            )
        rows[run.id]["artifact_references_sha256"] = digest(refs)
        if (i + 1) % 16 == 0:
            print(json.dumps({"read_only_artifact_inventory_runs": i + 1}), flush=True)
    return rows


def views(api, entity, project):
    from wandb_workspaces.workspaces.internal import execute_graphql

    query = 'query($entity:String,$project:String){project(name:$project,entityName:$entity){allViews(viewType:"project-view"){edges{node{id name displayName spec}}}}}'
    return execute_graphql(api, query, {"entity": entity, "project": project})["project"][
        "allViews"
    ]["edges"]


def main():
    import wandb
    import wandb_workspaces.reports.v2 as wr
    from wandb_workspaces.workspaces.internal import execute_graphql

    assert settings() == "online"
    entity = os.environ["WANDB_ENTITY"]
    project = os.environ["WANDB_PROJECT"]
    assert project == PROJECT_SLUG
    api = wandb.Api(timeout=60)
    receipt_path = OUT / "presentation_receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    rid = receipt["derived_run_id"]
    original_ids = set(receipt["original_run_ids"])
    assert rid not in original_ids and len(original_ids) == 63
    before_path = OUT / "presentation_rename_before.json"
    report_url = (
        "https://wandb.ai/"
        + entity
        + "/"
        + project
        + "/reports/"
        + receipt["report_url"].split("/reports/", 1)[1]
    )
    report = wr.Report.from_url(report_url)
    grids = [b for b in report.blocks if isinstance(b, wr.PanelGrid)]
    assert len(grids) == 6 and sum(len(g.panels) for g in grids) == 18
    panel_hash = digest(
        [
            [
                p._to_model().model_dump(mode="json", by_alias=True, exclude_none=True)
                for p in g.panels
            ]
            for g in grids
        ]
    )
    current_views = views(api, entity, project)
    assert len(current_views) == 1
    node = current_views[0]["node"]
    spec = json.loads(node["spec"]) if isinstance(node["spec"], str) else node["spec"]
    figures = list((ROOT / "reports/defense/figures").glob("*"))
    asset_hashes = {str(p.relative_to(ROOT)): sha(p) for p in figures if p.is_file()}
    if before_path.exists():
        before = json.loads(before_path.read_text())
    else:
        before = {
            "runs": snapshot(api, entity, project),
            "workspace": node,
            "workspace_panel_sha256": digest(spec["section"]["panelBankConfig"]),
            "report_title": report.title,
            "report_panel_sha256": panel_hash,
            "asset_sha256": asset_hashes,
        }
        write(before_path, before)
    assert set(before["runs"]) == original_ids | {rid}
    # Send only the two metadata fields. Public Run.update also writes config/summary,
    # so it is deliberately not used here.
    run = api.run(entity + "/" + project + "/" + rid)
    query = "mutation RenamePresentationRun($id:String!,$display:String!){upsertBucket(input:{id:$id,displayName:$display}){bucket{id name displayName}}}"
    execute_graphql(api, query, {"id": run.storage_id, "display": PRESENTATION_DISPLAY_NAME})
    # Preserve the exact existing view and panel spec, changing only identity filters.
    changed = copy.deepcopy(spec)
    for runset in changed["section"]["runSets"]:
        for item in runset.get("filters", {}).get("filters", []):
            if item.get("key", {}).get("name") in {"displayName", "name"} and item.get("value") in {
                rid,
                PRESENTATION_DISPLAY_NAME,
            }:
                item["key"]["name"] = "name"
                item["value"] = rid
    mutation = 'mutation RenameWorkspace($id:ID,$entity:String,$project:String,$name:String,$display:String,$spec:String){upsertView(input:{id:$id,entityName:$entity,projectName:$project,name:$name,displayName:$display,type:"project-view",spec:$spec}){view{id name} inserted}}'
    result = execute_graphql(
        api,
        mutation,
        {
            "id": node["id"],
            "entity": entity,
            "project": project,
            "name": node["name"],
            "display": WORKSPACE_TITLE,
            "spec": json.dumps(changed),
        },
    )
    assert not result["upsertView"]["inserted"], "Expected existing workspace view"
    report.title = REPORT_TITLE
    report.blocks[0] = wr.H1(REPORT_TITLE)
    for grid in grids:
        for runset in grid.runsets:
            runset.filters = f"ID == '{rid}'"
    report.save()
    base = receipt["derived_run_url"].split("/runs/", 1)[0]
    receipt.update(
        workspace_title=WORKSPACE_TITLE,
        report_title=REPORT_TITLE,
        derived_run_display_name=PRESENTATION_DISPLAY_NAME,
        report_url=base + "/reports/" + report.url.replace(chr(92), "/").split("/reports/", 1)[1],
    )
    write(receipt_path, receipt)
    # Read back the saved objects, not just the local construction.
    saved_view = views(api, entity, project)
    assert len(saved_view) == 1
    saved_node = saved_view[0]["node"]
    assert saved_node["id"] == node["id"] and saved_node["displayName"] == WORKSPACE_TITLE
    saved_spec = (
        json.loads(saved_node["spec"])
        if isinstance(saved_node["spec"], str)
        else saved_node["spec"]
    )
    assert digest(saved_spec["section"]["panelBankConfig"]) == before["workspace_panel_sha256"]
    for rs in saved_spec["section"]["runSets"]:
        assert any(
            f["key"]["name"] == "name" and f["value"] == rid for f in rs["filters"]["filters"]
        )
    saved_report = wr.Report.from_url(
        "https://wandb.ai/"
        + entity
        + "/"
        + project
        + "/reports/"
        + receipt["report_url"].split("/reports/", 1)[1]
    )
    assert saved_report.title == REPORT_TITLE
    saved_grids = [b for b in saved_report.blocks if isinstance(b, wr.PanelGrid)]
    assert len(saved_grids) == 6
    assert (
        digest(
            [
                [
                    p._to_model().model_dump(mode="json", by_alias=True, exclude_none=True)
                    for p in g.panels
                ]
                for g in saved_grids
            ]
        )
        == before["report_panel_sha256"]
    )
    assert all(
        any(
            f["key"] == {"section": "run", "name": "name"} and f["value"] == rid
            for f in rs._to_model().model_dump(mode="json", by_alias=True, exclude_none=True)[
                "filters"
            ]["filters"]
        )
        for g in saved_grids
        for rs in g.runsets
    )
    headings = [b.text for b in saved_report.blocks if isinstance(b, wr.H1)]
    assert headings[1:] == receipt["sections"] and not any(
        re.search(r"\bdefense\b", h, re.I) for h in headings
    )
    visible_prose = " ".join(getattr(b, "text", "") for b in saved_report.blocks)
    assert all(w in visible_prose for w in ["INVALID", "INCOMPLETE", "0/24"])
    after = snapshot(api, entity, project)
    write(OUT / "presentation_rename_after.json", after)
    assert set(after) == set(before["runs"])
    for key, original in before["runs"].items():
        expected = dict(original)
        if key == rid:
            expected["name"] = PRESENTATION_DISPLAY_NAME
            # W&B's legacy description field mirrors displayName for this run.
            if original["description"] == original["name"]:
                expected["description"] = PRESENTATION_DISPLAY_NAME
        assert after[key] == expected, "Unexpected evidence change: " + key
    assert {str(p.relative_to(ROOT)): sha(p) for p in figures if p.is_file()} == before[
        "asset_sha256"
    ]
    saved_run = api.run(entity + "/" + project + "/" + rid)
    summary = dict(saved_run.summary)
    media = []
    for name, value in summary.items():
        if name.startswith("defense/figures/"):
            ref = dict(value)
            assert ref["_type"] == "image-file" and saved_run.file(ref["path"]).size > 0
            media.append(name)
        elif name.startswith("defense/tables/"):
            ref = dict(value)
            assert ref["_type"] == "table-file" and ref["nrows"] > 0
            media.append(name)
    assert len(media) == 18
    write(OUT / "workspace_presentation_saved.json", saved_spec)
    write(
        OUT / "presentation_rename_verification.json",
        {
            "status": "PASS",
            "original_runs": 63,
            "total_runs": 64,
            "derived_run_id_unchanged": rid,
            "derived_display_name": PRESENTATION_DISPLAY_NAME,
            "workspace_title": WORKSPACE_TITLE,
            "report_title": REPORT_TITLE,
            "sections": 6,
            "figures": 12,
            "tables": 6,
            "nonempty_media_bindings": 18,
            "history_config_summary_artifact_digests_unchanged": True,
            "all_local_figure_table_hashes_unchanged": True,
            "stable_ID_filters": True,
            "scientific_warnings_preserved": True,
            "workspace_url": receipt["workspace_url"],
            "report_url": receipt["report_url"],
            "run_url": receipt["derived_run_url"],
            "browser_visual_check": "Not performed; saved API objects verified",
        },
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "workspace_url": receipt["workspace_url"],
                "report_url": receipt["report_url"],
                "run_url": receipt["derived_run_url"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

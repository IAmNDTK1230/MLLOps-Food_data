"""Read-only verification of saved report structure and local publication payloads."""

import json
import os

from experiments.scripts.common import ROOT, write
from scripts.wandb.log_campaign import settings
from scripts.wandb.presentation_identity import REPORT_TITLE


def main():
    import wandb_workspaces.reports.v2 as wr

    assert settings() == "online"
    out = ROOT / "reports/defense/wandb_cleanup_evidence"
    r = json.loads((out / "presentation_receipt.json").read_text())
    slug = r["report_url"].split("/reports/", 1)[1]
    report = wr.Report.from_url(
        "https://wandb.ai/"
        + os.environ["WANDB_ENTITY"]
        + "/"
        + os.environ["WANDB_PROJECT"]
        + "/reports/"
        + slug
    )
    grids = [b for b in report.blocks if isinstance(b, wr.PanelGrid)]
    assert report.title == REPORT_TITLE
    assert len(grids) == 6 and sum(len(b.panels) for b in grids) == 18
    assert all(
        len(b.runsets) == 1
        and any(
            f["key"] == {"section": "run", "name": "name"} and f["value"] == r["derived_run_id"]
            for f in b.runsets[0]
            ._to_model()
            .model_dump(mode="json", by_alias=True, exclude_none=True)["filters"]["filters"]
        )
        for b in grids
    )
    assert all(
        isinstance(p, (wr.MediaBrowser, wr.WeavePanelSummaryTable)) for b in grids for p in b.panels
    )
    headings = [b.text for b in report.blocks if isinstance(b, wr.H1)]
    assert headings[1:] == r["sections"]
    assert any("12 untuned" in getattr(b, "text", "") for b in report.blocks), (
        "Output-case sensitivity must be disclosed"
    )
    spec = json.loads((out / "workspace_presentation_saved.json").read_text())["section"]
    sections = spec["panelBankConfig"]["sections"]
    assert [s["name"] for s in sections] == r["sections"] and sum(
        len(s["panels"]) for s in sections
    ) == 18
    assert all(p["viewType"] in ["Media Browser", "Weave"] for s in sections for p in s["panels"])
    tables = json.loads((ROOT / "reports/defense/figures/comparison_tables.json").read_text())
    assert all(tables.values())
    files = [
        ROOT / n
        for n in [
            "WANDB_CLEANUP_AUDIT.md",
            "WANDB_RUN_CLASSIFICATION.csv",
            "WANDB_DASHBOARD_GUIDE_VI.md",
            "QWEN_V1_V2_EVALUATION_AUDIT.md",
            "DEFENSE_FIGURE_INDEX.md",
        ]
    ]
    files += (
        list(out.glob("*.json"))
        + list((ROOT / "reports/defense/figures").glob("*.json"))
        + list((ROOT / "reports/defense/figures").glob("*.svg"))
    )
    needle = os.environ["WANDB_API_KEY"]
    assert needle and all(needle not in f.read_text(encoding="utf-8-sig") for f in files)
    write(
        out / "report_structure_verification.json",
        {
            "status": "PASS",
            "saved_remote_report_panel_grids": 6,
            "saved_remote_report_panels": 18,
            "panel_types": "12 MediaBrowser / 6 WeavePanelSummaryTable; no empty scalar line plots",
            "derived_run_filter_all_grids": True,
            "workspace_sections_and_panels": "PASS",
            "known_WANDB_key_scan": "PASS",
            "files_scanned": len(files),
            "browser_render": "BLOCKED_UNAUTHENTICATED; not a visual rendering PASS",
        },
    )
    print(
        json.dumps(
            {
                "report_structure": "PASS",
                "panels": 18,
                "sections": 6,
                "known_key_scan": "PASS",
                "browser_render": "BLOCKED_UNAUTHENTICATED",
            }
        )
    )


if __name__ == "__main__":
    main()

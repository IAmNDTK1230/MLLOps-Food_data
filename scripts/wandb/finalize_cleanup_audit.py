"""CPU-only cleanup verification and documentation from frozen evidence; no ML imports."""

import ast
import collections
import csv
import itertools
import json
import re
import sqlite3
import time

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    csv_write,
    sha,
    write,
)
from experiments.scripts.common import RUNS as RUNS

AUDIT_DIR = ROOT / "reports/defense/wandb_cleanup_evidence"
F = ROOT / "reports/defense/figures"
E = ROOT / "experiments/evaluations"


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def md(p, s):
    p.write_text(s.strip() + "\n", encoding="utf-8")


def normalize(rows, lower=False):
    return sorted(
        [
            tuple(
                v.casefold()
                if lower and isinstance(v, str)
                else round(v, 2)
                if isinstance(v, float)
                else v
                for v in row
            )
            for row in rows
        ],
        key=repr,
    )


def main():
    pair = load(E / f"{CAMPAIGN}_qwen_before_after_v2.json")
    secondary = load(E / f"{CAMPAIGN}_qwen_seed123_evaluation_v2.json")["evaluation"]
    core = [pair["before"], pair["after"], secondary]
    core_ids = {r["run_id"] for r in core}
    cases = [
        json.loads(x)
        for x in (ROOT / "experiments/datasets/private/sql_weak_v2/test.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    diag = []
    examples = []
    db = ROOT / "experiments/datasets/private/sql_weak_v1/canonical_snapshot.sqlite"
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        for condition in core:
            predictions = load(
                ROOT / f"experiments/predictions/{CAMPAIGN}/{condition['run_id']}.json"
            )
            assert len(predictions) == 24 and [x["id"] for x in predictions] == [
                x["id"] for x in cases
            ]
            counts = collections.Counter()
            _samples = []
            for p, c in zip(predictions, cases, strict=False):
                assert not p["execution_correct"]
                sql = (
                    re.sub(r"^```(?:sql)?\s*|\s*```$", "", p["generated_sql"].strip(), flags=re.I)
                    .strip()
                    .removesuffix(";")
                )
                counts["generation_cap_hits"] += p["output_tokens"] >= 96
                row = {
                    "run_id": condition["run_id"],
                    "case_id": c["id"],
                    "family": c["scenario"],
                    "generated_sql": p["generated_sql"],
                    "reference_sql": c["completion"],
                    "official_execution_correct": False,
                }
                if not p["safe"]:
                    counts["policy_rejected"] += 1
                    row["category"] = "policy_rejected"
                else:
                    deadline = time.monotonic() + 5
                    conn.set_progress_handler(
                        lambda deadline=deadline: int(time.monotonic() > deadline), 10000
                    )
                    try:
                        actual = conn.execute(sql).fetchall()
                        expected = c["reference_rows"]
                        counts["executable_wrong"] += 1
                        row["category"] = "executable_wrong"
                        exact = normalize(actual) == normalize(expected)
                        case_only = not exact and normalize(actual, True) == normalize(
                            expected, True
                        )
                        col_only = False
                        if actual and expected and len(actual[0]) == len(expected[0]) <= 4:
                            col_only = not exact and any(
                                normalize([[r[i] for i in perm] for r in actual], True)
                                == normalize(expected, True)
                                for perm in itertools.permutations(range(len(actual[0])))
                            )
                        counts["case_normalization_only_matches"] += case_only
                        counts["column_permutation_or_case_matches"] += col_only
                        row.update(
                            returned_rows=len(actual),
                            reference_rows=len(expected),
                            returned_column_count=len(actual[0]) if actual else None,
                            reference_column_count=len(expected[0]) if expected else None,
                            case_only_match=case_only,
                            column_permutation_or_case_match=col_only,
                        )
                    except sqlite3.Error as err:
                        counts["execution_invalid"] += 1
                        category = (
                            "no such column"
                            if "no such column" in str(err)
                            else "syntax_error"
                            if "syntax" in str(err)
                            else type(err).__name__
                        )
                        counts[category] += 1
                        row.update(category="execution_invalid", sqlite_error_category=category)
                # SQL only, no raw customer content or row values in this public diagnostic.
                examples.append(row)
            diag.append(
                {
                    "run_id": condition["run_id"],
                    "condition": condition["condition"],
                    "n": 24,
                    "official_correct": 0,
                    **dict(counts),
                }
            )
    write(AUDIT_DIR / "sql_format_diagnostics.json", diag)
    write(AUDIT_DIR / "sql_case_audit.json", examples)
    # Refine execution versus acceptance without importing local experiments.
    rows = list(
        csv.DictReader(
            (ROOT / "WANDB_RUN_CLASSIFICATION.csv").open(encoding="utf-8-sig", newline="")
        )
    )
    rows = [r for r in rows if r["category"] != "DERIVED_REPORT"]
    for r in rows:
        final = ROOT / r["local_final_manifest"] if r["local_final_manifest"] else None
        r["used_artifact_reference_count"] = 0 if r["location"] == "ONLINE" else ""
        r["execution_evidence"] = (
            "FINAL_MANIFEST_PRESENT" if final and final.is_file() else "NO_FINAL_MANIFEST"
        )
        r["acceptance_status"] = (
            "INVALID FOR QUALITY CLAIMS"
            if r["evidence_status"] == "INVALID FOR QUALITY CLAIMS"
            else "BOUNDED_MEASUREMENT_ONLY"
        )
        if r["location"] == "LOCAL_ONLY" and r["run_id"] in core_ids:
            r.update(
                evidence_status="COMPLETED LOCAL CORRECTIVE EVALUATION / NOT ONLINE",
                acceptance_status="NEGATIVE RESULT; NOT INDEPENDENT HUMAN QA",
            )
        elif (
            r["location"] == "LOCAL_ONLY"
            and r["group"] in ["qwen-before-after", "rag-ablation"]
            and r["evidence_status"] != "INVALID FOR QUALITY CLAIMS"
        ):
            r.update(
                evidence_status="INCOMPLETE ACCEPTANCE",
                acceptance_status="INCOMPLETE",
                note="Raw local outputs/final manifest may exist. Pretrained-base, few-shot and RAG acceptance is incomplete; no PASS claim.",
            )
    receipt = load(AUDIT_DIR / "presentation_receipt.json")
    new = {k: "" for k in rows[0]}
    new.update(
        run_id=receipt["derived_run_id"],
        location="ONLINE",
        url=receipt["derived_run_url"],
        group=receipt.get("derived_run_group", "foody-presentation"),
        category="DERIVED_REPORT",
        state="finished",
        evidence_status="DERIVED REPORT ONLY",
        execution_evidence="12 images and 6 tables from existing evidence",
        acceptance_status="NO NEW EXPERIMENT",
        note="One media/table run; not included in model experiment totals",
    )
    rows.append(new)
    csv_write(ROOT / "WANDB_RUN_CLASSIFICATION.csv", rows)
    # Test only logging contracts with a fake run. No SDK init, model, GPU or service calls.
    from scripts.wandb.representation import (
        log_final_representation,
        log_training_history,
        numeric_scalars,
    )

    class Fake:
        def __init__(self):
            self.summary = {}
            self.logs = []
            self.axes = []

        def log(self, x):
            self.logs.append(x)

        def define_metric(self, *a, **k):
            self.axes.append((a, k))

    r = Fake()
    assert dict(
        numeric_scalars(
            {"score": 0.5, "confusion_matrix": [[1]], "nested": {"x": 2}, "values": [1, 2]}
        )
    ) == {"score": 0.5, "nested/x": 2}
    log_final_representation(r, {"score": 0.5}, None)
    assert r.summary == {"results/score": 0.5} and not r.logs
    assert log_training_history(r, [{"epoch": 1, "training_loss": 0.3}], "qwen-before-after") == 0
    assert (
        log_training_history(
            r,
            [
                {"epoch": 2, "training_loss": 0.3, "evaluation_loss": 0.4},
                {"step": 8, "gradient_norm": 1.2, "learning_rate": 0.0002, "training_loss": 0.5},
            ],
            "qwen-qlora-final",
        )
        == 2
    )
    assert r.logs[0]["epoch"] == 2 and r.logs[1]["global_step"] == 8
    scripts = [
        "representation.py",
        "log_campaign.py",
        "enrich_summaries.py",
        "log_figures.py",
        "audit_dashboard.py",
        "build_defense_figures.py",
        "publish_defense_dashboard.py",
        "finalize_cleanup_audit.py",
        "verify_presentation_readonly.py",
        "audit_used_artifacts.py",
    ]
    for name in scripts:
        ast.parse((ROOT / "scripts/wandb" / name).read_text(encoding="utf-8-sig"))
    figures = load(F / "figure_manifest.json")
    assert len(figures) == 12
    for fig in figures:
        assert sha(ROOT / fig["png"]) == fig["png_sha256"]
        assert (ROOT / fig["svg"]).stat().st_size > 0
        for k in ["dataset", "split", "n", "metric_definition", "source_run_ids", "limitations"]:
            assert fig[k]
    verification = load(AUDIT_DIR / "panel_binding_verification.json")
    assert (
        verification["status"] == "PASS"
        and len(verification["panels"]) == 18
        and verification["original_numeric_summary_changes"] == []
    )
    write(
        AUDIT_DIR / "local_verification.json",
        {
            "logging_contract": "PASS",
            "python_AST_files": len(scripts),
            "figure_pairs": 12,
            "caption_metadata": "PASS",
            "PNG_SVG_integrity": "PASS",
            "SQL_diagnostics": "READ_ONLY_EXISTING_OUTPUTS_ONLY",
            "GPU_model_loads": 0,
            "training_inference_indexing_started": False,
            "figure_visual_QA": "PhoBERT curves and Qwen negative-result figure inspected; readable axes and source footers",
            "browser_render_check": "BLOCKED unauthenticated private report; not claimed PASS",
        },
    )
    old = ROOT / "logs/defense_resume_state.json"
    state = load(old)
    state.update(
        active_exec_session=None,
        active_stage="Previous training campaign superseded by W&B cleanup-only instruction",
        remaining=[
            "No training/inference/indexing/sweep authorized by current task. Dashboard browser render check requires authenticated session."
        ],
        cleanup_report=str((ROOT / "WANDB_CLEANUP_AUDIT.md").relative_to(ROOT)),
    )
    write(old, state)
    sections = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(receipt["sections"]))
    counts = collections.Counter(r["evidence_status"] for r in rows)
    md(
        ROOT / "WANDB_CLEANUP_AUDIT.md",
        f"""# W&B cleanup audit — 2026-11-25

## Outcome
Existing 63 online runs preserved; exactly one clearly labeled derived-report run was added for 12 figures and six comparison tables. No new ML experiment, training, inference, hyperparameter sweep or indexing was started. No models, datasets, accepted indexes, production services, Docker volumes or portable ZIP were modified by this cleanup.

[Curated workspace]({receipt["workspace_url"]}) · [Foody Intelligence experiment report]({receipt["report_url"]}) · [Derived report run]({receipt["derived_run_url"]}  )

## Inventory and evidence validity
All 63 online runs were inspected for group, tags, config, history, summary and logged/used artifact references. The inventory found 29 logged wandb-history references and zero used artifact references; no online model-weight artifact registry is established by these references. There are also 39 local-only records; these were not blindly uploaded. The CSV contains those 102 source records plus the derived report row. Original online execution inventory: 18 baseline runs (12 validation trials, six final retrainings), eight PhoBERT validation trials, two PhoBERT final trainings, eight invalid SQL-v1 runs, 21 retrieval conditions and six audit/statistical-analysis runs. A finished SDK status is execution metadata, not scientific acceptance.

Final CSV status counts: `{json.dumps(dict(counts))}`. Classification separates execution evidence from acceptance. Pretrained-base, few-shot and RAG ablation acceptance remains **INCOMPLETE**, even where local outputs exist. The three complete local corrective SQL-v2 evaluations are retained as negative results, not independent human QA. Historical imports and read-only audits are identified separately.

## Why the old panels were empty
The audit found 3,826 numeric keys present only in summary, including 1,792 scalar confusion-matrix cells. The old enrichment code recursively flattened arrays; the auto workspace made time-series panels for keys with no history. Mixed experiment groups had incompatible keys; final evaluations also logged a single scalar point and an enumeration index that was not an optimizer step. Selecting such runs in a line panel produced “There's no data for the selected runs.” Missing values were not reconstructed or fabricated.

## Presentation changes
The existing personal workspace view was updated in place, with automatic panel generation disabled. It now has six explicit sections and 18 curated media/table panels. Raw scalar keys and old histories were retained for forensic access. One cross-run media/table home avoids adding unrelated comparisons to individual model histories. The report presents the six sections without duplicating the experiments:

{sections}

Eight original online SQL-v1 runs received explicit INVALID_FOR_QUALITY_CLAIMS tags and additive status annotations; their numeric results were preserved. Source v2 results are local artifacts referenced by run ID in captions, not falsely represented as original online runs. The derived run contains no raw review datasets, model weights or credentials. Existing privacy permissions were not expanded.

## Future logging changes
`scripts/wandb/representation.py` logs real epoch/optimizer histories with defined epoch/global_step axes, final scalar metrics to summary, per-aspect comparisons to Tables and confusion counts to a matrix plot. Array cells are never exploded into scalar keys. `log_campaign.py` defaults to existing run IDs, never replays existing histories and requires explicit opt-in for genuinely new experiments. `log_figures.py` requires an existing derived-report ID and a checksum-verified manifest; identical manifests are skipped. The original audit snapshot is guarded against accidental overwrite. Dashboard tool versions are pinned separately in scripts/wandb/requirements-dashboard.txt. Bulk experiment logging was not executed during cleanup.

## Actual verification
- PASS: original 63 run identities preserved; 64 total = 63 original + one derived report.
- PASS: every original non-internal numeric summary value compared against the pre-cleanup snapshot; zero changes.
- PASS: 12 nonempty uploaded image files and six tables with exact positive row counts; all 18 panel keys resolve to populated summary media.
- PASS: saved remote report has six PanelGrids and 18 media/table panels, all filtered to the derived run. Saved workspace has the same six named sections and 18 panels; automatic panels disabled. No scalar-only time-series or individual matrix-cell presentation panels.
- PASS: logging contract checks, Python AST validation, 12 PNG/SVG pairs and caption/hash checks.
- PASS: read-only SQL diagnostics using existing predictions; no model execution or TEST tuning.
- PASS: accepted ABSA, relevance and Qwen GGUF hashes plus the existing portable ZIP SHA256 match accepted values; see protected_artifact_verification.json.
- PASS: known W&B credential scan of cleanup documents, evidence JSON, figure JSON and SVG sources; no configured API key found. This is a scoped check, not a blanket project-wide security certification.
- BLOCKED: browser rendering verification. The separate browser is unauthenticated and displays the private-report login restriction. No claim that every browser panel rendered successfully. An authenticated visual check remains required before presentation.
- SKIPPED: new training, inference, live-stack/cloud and full human semantic acceptance; outside this task's scope.

Evidence receipts: `reports/defense/wandb_cleanup_evidence/` (before snapshots, saved workspace, panel bindings, local verification, SQL case diagnostics). API data-binding checks establish populated sources; they do not replace the blocked browser rendering check. No claim of full acceptance is made.

## Scientific limits
SQL-v1 is INVALID FOR QUALITY CLAIMS. SQL-v2 is 0/24 for untuned, primary QLoRA and secondary QLoRA; no improvement claim is supported. See QWEN_V1_V2_EVALUATION_AUDIT.md. Retrieval is a small aspect-derived benchmark, not full Foody recall; hybrid confidence intervals include zero. Classification compares fixed VLSP test memberships with correlated aspect slots. Historical functional fallback results have different cohorts and cannot be relabeled as raw SQL generation accuracy.

## Provenance limits
The extraction has no Git repository; pre-run manifests hash selected sources but do not establish a committed pre-experiment state for all later code. W&B logged artifact references were inventoried; local checkpoint hashes are not evidence that weights were uploaded or registered as online model artifacts. Preserve the original manifests alongside these reports.
""",
    )
    md(
        ROOT / "QWEN_V1_V2_EVALUATION_AUDIT.md",
        """# Qwen SQL evaluation audit — 2026-11-25

## Decision
**SQL-v1 INVALID FOR QUALITY CLAIMS. SQL-v2: untuned 0/24, QLoRA seed42 0/24, QLoRA seed123 0/24.** No evidence of improved SQL execution accuracy. No model, prompt, hyperparameter, reference or frozen split was changed in this cleanup.

## Invalid v1 references
V1 used case-sensitive uppercase status predicates against mostly title-case values. The frozen snapshot contains Delivered=370754, DELIVERED=6, Cancelled=24323, CANCELLED=3, Refunded=10323. Equality with these weak references does not establish the intended business answer. Retain v1 outputs for forensics only; do not use v1 losses/accuracy to substantiate quality or model selection. Eight online v1 runs were annotated without deleting evidence. See `experiments/manifests/sql_weak_v1_invalidation.json` and `reports/defense/SQL_REFERENCE_CORRECTION_V2.md`.

## Corrected v2 dataset and coverage
`sql_weak_v2`: authored weak SQL, not human QA. Frozen memberships remain TRAIN128 /DEV16 /TEST24. The correction uses UPPER(order_status) in status predicates and makes observed schema/status semantics explicit. Independent Python aggregation against canonical CSVs previously verified 168 references. Answers changed for 26 TRAIN, 14 DEV and five TEST cases. Realized families: TRAIN5 /DEV2 /TEST2; TEST contains cancelled_share and status_breakdown, 12 each. This is a narrow SQLite proxy, not production PostgreSQL coverage.

V2 reuses the same cases after v1 TEST exposure: a corrective re-evaluation, **not a pristine independent test**. Selection used corrected DEV, no TEST-based tuning is authorized. Pretrained-base, few-shot and RAG ablation acceptance remains INCOMPLETE. Existing raw local follow-up outputs are not promoted to PASS.

## Exact measurement definition
The scorer strips an outer SQL fence and final semicolon; requires SELECT; rejects unsafe keywords and remaining semicolons/multiple statements. It executes only against an existing SQLite URI with mode=ro, query_only and a five-second progress deadline. A correct case requires safe execution, fact_order use and result equality. Rows are sorted by repr; floats round to two decimals. Column order and string case remain significant. Equality is over all 24 eligible cases, not only successful attempts. Legacy sql_syntax_valid actually measures SQLite execution validity including schema names; it is not grammar-only syntax validity.

The existing SQLGlot30.34.0 audit found parse success 1.0 untuned versus .5 primary adapter, while SQLite execution validity was .5 versus 0. Parsing does not prove schema resolution, safety or business correctness.

## Conditions and sources
Untuned Qwen2.5-3B-Instruct and both adapters used matching NF4/FP16 compute with FP32 non-quantized preparation, deterministic generation and max_new_tokens=96. Primary adapter rank32/alpha64/LR2e-4/dropout.05; seed123 reused selected configuration, not the best TEST seed. Official safetensor revision aa8e72537993ba99e69dfaafa59ed015b17504d1; these experimental adapters do not replace production GGUF.

| Condition | Source evaluation run ID | Correct / eligible |
|---|---|---|
"""
        + "\n".join(f"| {r['condition']} | `{r['run_id']}` | 0/24 |" for r in core)
        + f"""

Primary adapter SHA256: `7004459eff82a6aaf1ecd00467c9f873089dc6242f97c0c360f825b98dcc8d68`. Secondary: `88c5ee22c323470b8f8dc9d70e0d52684fd8be239daf02362506af494c1e903c` (existing training manifests).

## Existing-output failure and formatting investigation
This cleanup executed read-only SQL only for predictions already accepted by the original safety flag. It never repaired generated SQL or executed policy-rejected multi-statements. Diagnostic counts (not new official scores):

```json
{json.dumps(diag, indent=2)}
```

**Important formatting sensitivity:** all12 executable untuned status-breakdown cases match the stored reference results after casefolding output strings. The generated query groups by UPPER(order_status), whereas the reference preserves stored order_status text. This explains12strict failures on this frozen sample; it does not fix the other12 schema failures. Case-insensitive grouping could also merge distinct stored groups in other data. The prompt explicitly requested preserving stored status text, so the strict0/24 is retained. No additional column-order-only matches were found; the12permutation-or-case matches are the same12case-only matches, not24rescued cases. Neither adapter has a case/permutation-only match. This is a scorer sensitivity diagnosis, not an independently validated semantic accuracy score.

Case-level generated SQL, reference SQL, family, failure category and shape/case/permutation checks are in `reports/defense/wandb_cleanup_evidence/sql_case_audit.json`. No customer comments or returned row values were copied into that file. Checks allow case normalization and permutations of up to four output columns for diagnosis only; official scores remain unchanged. Missing/extra columns, wrong aggregate intent, invented schema names, syntax errors and policy rejection must not be explained away as formatting.

Examples: the secondary adapter answers a cancellation-share question with AVG(COALESCE(total_amount,sales_amount)), a different business quantity. Primary untuned diagnostics include no-such-column errors; the primary adapter includes syntax errors and policy-rejected outputs. Twelve primary before and twelve after outputs reached the 96-token cap; truncation is plausible for those outputs, but cap hits alone do not establish the cause. Increasing the budget on locked TEST would constitute a new experiment and was not done.

## Interpretation for model evaluation
Training/DEV target loss measures token fit, not executable business SQL accuracy. Six DEV trials do not constitute an independent alpha sweep (alpha=2rank). Neither low loss nor valid grammar supports a QLoRA improvement claim. Historical Sales25/25 and Cross24/25 measure application behavior with verified fallback on different cohorts; raw SQL7/15 is a separate historical conditional metric. C19 remains an unresolved semantic failure. Full human QA, general SQL-family coverage and independent base/few-shot/RAG acceptance remain outstanding.

Frozen sources: `experiments/datasets/manifests/sql_weak_v2.json`, v2 test.jsonl, `qwen_before_after_v2`, `qwen_seed123_evaluation_v2`, `sql_error_diagnostics_v2`, `sql_syntax_diagnostics_v2` under `experiments/evaluations/defense_20261124_v1_*`. No TEST tuning or model generation occurred during this audit.
""",
    )
    md(
        ROOT / "WANDB_DASHBOARD_GUIDE_VI.md",
        f"""# Foody Intelligence — Hướng dẫn Experiment Dashboard

[Mở báo cáo W&B](    {receipt["report_url"]}) · [Mở workspace đã sắp xếp]({receipt["workspace_url"]}         )

Đăng nhập bằng tài khoản có quyền xem project. Không đổi báo cáo sang public để bỏ qua lỗi đăng nhập. Tên hiển thị run là `foody-experiment-summary-20261125`; giữ bộ lọc ID `                                         {receipt["derived_run_id"]}`: đây là một run tổng hợp bảng/hình từ bằng chứng có sẵn, không phải lần huấn luyện mới. 63 run gốc vẫn được giữ nguyên.

## Thứ tự trình bày
{sections}

1. Model Comparison: giải thích fixed TEST500 VLSP, TF-IDF+LR/SVM ba seed và PhoBERT hai seed. Phân biệt F1 theo slot với F1 của aspect/polarity được nhắc tới. Không gộp các seed thành nhiều mẫu TEST độc lập.
2. PhoBERT: đường cong chỉ dùng epoch thực; chọn tham số bằng DEV đã loại 38 văn bản trùng TRAIN, còn 1252 mẫu. Không chọn seed dựa trên TEST.
3. Qwen: v1 **INVALID FOR QUALITY CLAIMS**. DEV loss không phải SQL accuracy; alpha phụ thuộc rank. Không nói QLoRA cải thiện SQL.
4. Retrieval: 36 truy vấn dẫn xuất từ aspect trên 500 review TEST; không phải recall toàn bộ Foody. Encoder giới hạn 128 token; chunk dài có truncation. Khoảng tin cậy chênh lệch hybrid chứa 0.
5. RAG/SQL: v2 untuned, seed42, seed123 đều **0/24**. Tách kết quả sinh SQL thô khỏi fallback ứng dụng. Pretrained-base, few-shot và RAG acceptance là **INCOMPLETE**.
6. System: chỉ báo latency model và token đã đo; CPU/GPU khác nhau. Không suy ra SLA dịch vụ hoặc cloud acceptance.

## Kiểm tra trước khi bảo vệ
- Mở đủ sáu phần; tổng cộng 12 hình và sáu bảng. Không bật lại automatic panels.
- Xác nhận từng hình/bảng tải được; không có “There's no data”, “No runs” hay bảng trống. Kiểm tra khi đăng nhập: phiên duyệt tự động hiện chưa đăng nhập nên chưa xác nhận render thực tế.
- Mỗi hình có dataset/split/n/định nghĩa metric/source run IDs/giới hạn; PNG/SVG nằm trong reports/defense/figures.
- Nếu cần kiểm tra run gốc, mở trang Runs riêng và đọc summary cuối hoặc history epoch/step đúng loại; đừng kéo scalar summary vào line chart.
- Không diễn giải SDK finished là PASS. Đọc execution_evidence và acceptance_status trong WANDB_RUN_CLASSIFICATION.csv.

## Quy ước logging cho lần chạy tương lai
Dùng wandb.log cho điểm epoch/global_step có thật; summary cho scalar cuối; Table cho so sánh; heatmap cho confusion matrix. Không tạo time series giả, run riêng từng metric hoặc upload lại hàng loạt. Cleanup này chỉ thêm một derived-report run; không huấn luyện, inference hay tạo index mới. Lưu bằng chứng gốc khi sửa cách trình bày.

Đối chiếu WANDB_CLEANUP_AUDIT.md, QWEN_V1_V2_EVALUATION_AUDIT.md và DEFENSE_FIGURE_INDEX.md. Trạng thái còn thiếu phải trình bày INCOMPLETE/SKIPPED, không chuyển thành PASS.
""",
    )
    lines = [
        "# Foody Intelligence — Figure Index — 2026-11-25",
        "",
        "12 PNG/SVG pairs generated only from existing numeric artifacts. No inference or retraining. All figures are published in the single derived-report run. Browser rendering remains blocked by authentication; API bindings are populated.",
        "",
        f"[W&B report]({receipt['report_url']})",
        "",
    ]
    for r in figures:
        lines.extend(
            [
                f"## {r['id']} — {r['title']}",
                "",
                f"[PNG]({r['png'].replace(chr(92), '/')}) · [SVG]({r['svg'].replace(chr(92), '/')})",
                "",
                f"Dataset: {r['dataset']}; split: {r['split']}; n: {r['n']}.",
                f"Metric: {r['metric_definition']}.",
                f"Source run IDs: {', '.join('`' + x + '`' for x in r['source_run_ids'])}.",
                f"Limitations: {r['limitations']}",
                f"PNG SHA256: `{r['png_sha256']}`; SVG SHA256: `{sha(ROOT / r['svg'])}`.",
                "",
            ]
        )
    lines += [
        "## No fabricated figures",
        "",
        "Incomplete base/few-shot/RAG conditions are status rows, not invented quality bars. SQL-v1 is excluded from quality figures. No full-corpus retrieval recall, full semantic hallucination score, independent human QA, cloud SLO or new live-service latency chart exists. Historical fallback metrics are explicitly labeled and use different denominators.",
    ]
    md(ROOT / "DEFENSE_FIGURE_INDEX.md", "\n".join(lines))
    print(
        json.dumps(
            {
                "deliverables": 5,
                "classification_rows": len(rows),
                "sql_conditions_audited": 3,
                "figure_pairs": 12,
                "logging_contract": "PASS",
                "browser_render": "BLOCKED_AUTHENTICATION",
            }
        )
    )


if __name__ == "__main__":
    main()

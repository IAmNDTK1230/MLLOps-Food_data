"""Actual training/resource/policy figures plus explicitly historical and structural panels."""

import json

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from experiments.scripts.common import CAMPAIGN, ROOT, write


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    audit_ids = {
        r["group"]: r["run_id"]
        for r in load(ROOT / "experiments/manifests/audit_run_receipts.json")
    }
    out = ROOT / "experiments/reports/figures"
    mp = ROOT / "experiments/reports/figure_manifest.json"
    figures = [r for r in load(mp) if int(r["figure"][1:]) < 14]
    runs = ROOT / "experiments/runs" / CAMPAIGN
    plt.rcParams.update({"font.size": 10, "figure.dpi": 150, "savefig.bbox": "tight"})

    def save(n, title, scope, ids, interpretation, limitation):
        stem = f"F{n:02d}"
        fig = plt.gcf()
        fig.suptitle(stem + ". " + title, fontsize=12)
        for ext in ["png", "svg"]:
            fig.savefig(out / f"{stem}.{ext}")
        plt.close(fig)
        figures.append(
            {
                "figure": stem,
                "title": title,
                "dataset_split_n_conditions": scope,
                "run_ids": ids,
                "interpretation": interpretation,
                "limitation": limitation,
                "files": [str((out / f"{stem}.{ext}").relative_to(ROOT)) for ext in ["png", "svg"]],
            }
        )

    finals = [
        p
        for p in runs.glob("qwen-qlora-final_*/final_manifest.json")
        if load(p.parent / "initial_manifest.json")["protocol"].get("dataset") == "sql_weak_v2"
        and load(p)["results"]["config"]["seed"] == 42
    ]
    if finals:
        final = load(finals[0])["results"]
        history = [
            json.loads(s)
            for s in (finals[0].parent / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        steps = [r for r in history if "gradient_norm" in r]
        epochs = [r for r in history if "epoch" in r]
        fig, axs = plt.subplots(1, 3, figsize=(13, 4))
        axs[0].plot(
            [r["step"] for r in steps],
            [r["training_loss"] for r in steps],
            label="cumulative within epoch",
        )
        axs[0].scatter(
            [r["global_step"] for r in epochs],
            [r["evaluation_loss"] for r in epochs],
            label="DEV token loss",
            color="orange",
        )
        axs[0].set_ylabel("Assistant-token cross-entropy")
        axs[0].legend(fontsize=7)
        axs[1].plot([r["step"] for r in steps], [r["learning_rate"] for r in steps])
        axs[1].set_ylabel("Learning rate")
        axs[2].plot([r["step"] for r in steps], [r["gradient_norm"] for r in steps])
        axs[2].set_ylabel("Preclip gradient norm")
        [a.set_xlabel("Actual optimizer step") for a in axs]
        save(
            14,
            "QLoRA actual training diagnostics",
            "Weak SQL TRAIN128 / DEV16; seed42; selected adapter; 32 optimizer steps",
            [final["run_id"]],
            "Very low TRAIN loss does not guarantee lower DEV loss.",
            "Tiny weak dataset, one seed; cumulative training loss resets at each epoch; no invented step losses.",
        )
        fig, axs = plt.subplots(1, 2, figsize=(11, 4))
        axs[0].plot(
            [r["step"] for r in steps],
            [r["gpu_allocated_bytes"] / 1024**3 for r in steps],
            label="allocated",
        )
        axs[0].plot(
            [r["step"] for r in steps],
            [r["gpu_peak_bytes"] / 1024**3 for r in steps],
            label="allocated peak",
        )
        axs[0].set_xlabel("Optimizer step")
        axs[0].set_ylabel("GiB")
        axs[0].legend()
        candidates = [
            load(p)["results"]
            for p in runs.glob("qwen-qlora-sweep_*/final_manifest.json")
            if load(p.parent / "initial_manifest.json")["protocol"].get("dataset") == "sql_weak_v2"
        ]
        axs[1].scatter(
            [r["trainable_parameters"] / 1e6 for r in candidates],
            [r["training_seconds"] for r in candidates],
        )
        axs[1].set_xlabel("LoRA trainable parameters (millions)")
        axs[1].set_ylabel("Pilot training seconds")
        save(
            15,
            "Measured QLoRA resource costs",
            "RTX3060Laptop6GiB; selected final run + six one-epoch64-example pilots",
            [final["run_id"]] + [r["run_id"] for r in candidates],
            "Rank increases trainable state and measured memory; all recorded candidates fit.",
            "Torch allocated memory is not WDDM residency or host RAM; pilot runtime includes validation/checkpoint I/O.",
        )
    followpath = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_followup_v2.json"
    if followpath.exists():
        follow = load(followpath)
        rag = follow["rag"]
        fig, axs = plt.subplots(1, 2, figsize=(12, 4))
        names = [r["condition"] for r in rag]
        for ax, key in zip(
            axs, ["supported_answer_coverage", "citation_gold_proxy_success_over_all"], strict=False
        ):
            ax.bar(range(len(rag)), [r[key] for r in rag])
            ax.set_xticks(range(len(rag)), names, rotation=60, ha="right")
            ax.set_ylim(0, 1)
            ax.set_title(key)
        save(
            16,
            "RAG ablation: coverage and citation proxy",
            "6 derived VLSP TEST queries/condition; same evidence; complete short reviews; NF4 inference",
            [r["run_id"] for r in rag],
            "Validator may change coverage by abstaining; this is distinct from better raw generation.",
            "Not independent human QA, factual hallucination rate or free-form Vietnamese quality; n=6 is very small.",
        )
    qp = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json"
    if qp.exists():
        q = load(qp)
        raw = [q["before"], q["after"]]
        fig, axs = plt.subplots(1, 2, figsize=(12, 4))
        x = np.arange(2)
        w = 0.24
        for i, key in enumerate(
            [
                "model_sql_attempt_coverage",
                "model_sql_success_conditional_on_attempt",
                "execution_correct_over_all_eligible",
            ]
        ):
            axs[0].bar(
                x + (i - 1) * w,
                [r[key] or 0 for r in raw],
                width=w,
                label=key.replace("model_sql_", ""),
            )
        axs[0].set_xticks(x, ["Before", "After"])
        axs[0].set_ylim(0, 1)
        axs[0].legend(fontsize=7)
        axs[0].set_title("NEW weak SQL, 24 questions each")
        axs[1].bar(
            ["Sales functional\n25/25", "Cross functional\n24/25", "Raw SQL conditional\n7/15"],
            [1, 24 / 25, 7 / 15],
        )
        axs[1].set_ylim(0, 1)
        axs[1].set_title("HISTORICAL separate cohorts")
        save(
            17,
            "SQL model quality versus functional acceptance",
            "Left: new weak SQLite TEST24 per condition. Right: frozen historical Sales25/Cross25/raw-generation15; NOT new execution.",
            [r["run_id"] for r in raw],
            "Model attempts, conditional success and functional fallback acceptance have different denominators.",
            "Historical production and new proxy datasets differ; bars cannot establish before/after production improvement.",
        )
        categories = [
            "No SELECT attempt",
            "Rejected attempted SQL",
            "Execution invalid",
            "Executable wrong",
            "Execution correct",
        ]
        fig, axs = plt.subplots(1, 2, figsize=(12, 4))
        for ax, row, label in zip(axs, raw, ["Before", "After"], strict=False):
            pred = load(ROOT / f"experiments/predictions/{CAMPAIGN}/{row['run_id']}.json")
            counts = [0] * 5
            for p in pred:
                i = (
                    0
                    if not p["attempt"]
                    else 1
                    if not p["safe"]
                    else 2
                    if not p["syntax_valid"]
                    else 4
                    if p["execution_correct"]
                    else 3
                )
                counts[i] += 1
            ax.bar(range(5), counts)
            ax.set_xticks(range(5), categories, rotation=40, ha="right")
            ax.set_title(label)
            ax.set_ylabel("Question count /24")
        save(
            18,
            "Observed SQL error categories",
            "Same paired weak SQL TEST24; SELECT-only safe policy; no production fallback",
            [r["run_id"] for r in raw],
            "Non-SQL abstention is separated from rejected attempted SQL.",
            "Execution-invalid includes schema/function errors, not only grammar; execution equality can be accidental.",
        )
    # Structural diagrams contain no empirical quality claims.
    fig, axs = plt.subplots(1, 2, figsize=(12, 4))

    def boxes(ax, labels):
        ax.axis("off")
        positions = np.linspace(0.9, 0.1, len(labels))
        for i, (y, label) in enumerate(zip(positions, labels, strict=False)):
            ax.text(
                0.5,
                y,
                label,
                ha="center",
                va="center",
                bbox={"boxstyle": "round,pad=.5", "facecolor": "#e3f0ff", "edgecolor": "#25476a"},
                transform=ax.transAxes,
                fontsize=9,
            )
            if i + 1 < len(labels):
                ax.annotate(
                    "",
                    xy=(0.5, positions[i + 1] + 0.07),
                    xytext=(0.5, y - 0.07),
                    xycoords="axes fraction",
                    arrowprops={"arrowstyle": "->"},
                )

    boxes(
        axs[0],
        [
            "Segmented Vietnamese review",
            "Pinned PhoBERT-base-v2 / CLS",
            "Dropout0.1 / 12 heads ×4 states",
            "Aspect-presence + polarity predictions",
        ],
    )
    boxes(
        axs[1],
        [
            "Schema + question / chat template",
            "Frozen Qwen Instruct NF4 + LoRA adapters",
            "Assistant-only SQL loss / DEV selection",
            "Read-only experimental SQLite evaluation",
        ],
    )
    save(
        19,
        "Executed model architectures",
        "Structural diagram from source; not a performance plot",
        [audit_ids["phobert-token-resource-audit"]] + ([final["run_id"]] if finals else []),
        "Classification and SQL-generation use distinct labels and objectives.",
        "No causal claim from diagram; production GGUF is not the QLoRA training format.",
    )
    fig, axs = plt.subplots(1, 2, figsize=(12, 4))
    boxes(
        axs[0],
        [
            "Human VLSP4751 / pinned source hash",
            "Official TRAIN2961 / DEV1290 / TEST500",
            "DEV selection1252 after38 TRAIN overlaps",
            "Fit TRAIN / select DEV / evaluate fixed TEST",
        ],
    )
    boxes(
        axs[1],
        [
            "Historical canonical orders CSV405409",
            "Private SQLite: non-customer analytical fields",
            "Weak SQL TRAIN128 / DEV16 / TEST24",
            "Entity + scenario family + temporal grouping",
        ],
    )
    save(
        20,
        "Dataset lineage and fixed memberships",
        "Dataset manifest lineage; not newly invented split counts",
        [audit_ids["dataset-audit"]],
        "Original data spaces remain distinct; source hashes and memberships are preserved.",
        "Historical CSV is not a current live PostgreSQL count; weak SQL references are not human QA.",
    )
    audit = load(ROOT / "experiments/datasets/manifests/campaign_dataset_audit.json")
    extension = load(ROOT / "experiments/datasets/manifests/campaign_audit_extension.json")
    r = audit["rag"]
    o = extension["original_rag"]
    plt.figure(figsize=(7, 4))
    plt.bar(
        ["Portable sanitized\n20490 documents", "Original accepted\n20530 documents"],
        [r["over_limit_documents"] / r["rows"], o["over_limit_128"] / o["rows"]],
    )
    plt.ylabel("Document fraction exceeding effective128 tokens")
    plt.ylim(0, 0.25)
    save(
        21,
        "Real corpus embedding truncation",
        "Exact accepted tokenizer; aggregate read-only token audit; portable20490 vs original20530",
        [audit_ids["dataset-audit"], audit_ids["original-corpus-audit"]],
        "Roughly15%of one-review documents exceed the effective encoder limit.",
        "Different snapshots; this is truncation exposure, not an observed downstream error rate.",
    )
    phis = [load(p)["results"] for p in runs.glob("phobert-final_*/final_manifest.json")]
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    for r in phis:
        history = [
            json.loads(s)
            for s in (runs / r["run_id"] / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        samples = [s for s in history if "gradient_norm" in s]
        axs[0].plot(
            [s["step"] for s in samples],
            [s["gradient_norm"] for s in samples],
            label=f"seed{r['config']['seed']}",
        )
        axs[1].plot(
            [s["step"] for s in samples],
            [s["gpu_allocated_bytes"] / 1024**3 for s in samples],
            label=f"seed{r['config']['seed']}",
        )
    axs[0].set_ylabel("Preclip gradient norm")
    axs[1].set_ylabel("Torch allocated GiB")
    [a.set_xlabel("Actual optimizer step; every50steps sampled") for a in axs]
    [a.legend() for a in axs]
    save(
        22,
        "PhoBERT measured gradients and GPU allocation",
        "Final2seeds; full FP32; periodic actual samples only",
        [r["run_id"] for r in phis],
        "Gradient diagnostics and allocated memory complement prediction metrics.",
        "Only every50steps sampled; not total device residency, power or CPU memory.",
    )
    write(mp, figures)
    print(
        json.dumps(
            {"figure_pairs": len(figures), "RAG_generation_figure_available": followpath.exists()}
        )
    )


if __name__ == "__main__":
    main()

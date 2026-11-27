"""CPU-only presentation exports from frozen evidence; no experiment registration."""

import csv
import json
import textwrap

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from experiments.scripts.common import CAMPAIGN, ROOT, RUNS, csv_write, sha, write

OUT = ROOT / "reports/defense/figures"
E = ROOT / "experiments/evaluations"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "figure.dpi": 160, "savefig.bbox": "tight"})
    manifest = []
    tables = {}

    def save(key, title, dataset, split, n, definition, ids, limitations, section):
        fig = plt.gcf()
        fig.suptitle(title, fontsize=13)
        fig.subplots_adjust(bottom=0.32, top=0.87)
        caption = (
            f"Dataset: {dataset} | Split: {split} | n: {n}\nMetric: {definition}\nSource run IDs: "
            + ", ".join(ids)
            + "\nLimitations: "
            + limitations
        )
        wrapped = "\n".join(
            "\n".join(textwrap.wrap(line, 145, break_long_words=False))
            for line in caption.splitlines()
        )
        fig.text(0.02, 0.015, wrapped, fontsize=6.6, va="bottom", family="DejaVu Sans")
        for ext in ["png", "svg"]:
            fig.savefig(OUT / f"{key}.{ext}")
        plt.close(fig)
        manifest.append(
            {
                "id": key,
                "title": title,
                "dataset": dataset,
                "split": split,
                "n": n,
                "metric_definition": definition,
                "source_run_ids": ids,
                "limitations": limitations,
                "section": section,
                "png": str((OUT / f"{key}.png").relative_to(ROOT)),
                "svg": str((OUT / f"{key}.svg").relative_to(ROOT)),
                "png_sha256": sha(OUT / f"{key}.png"),
            }
        )

    bas = load(E / f"{CAMPAIGN}_baseline_results.json")
    phi = load(E / f"{CAMPAIGN}_phobert_results.json")
    models = [{**r, "model": r["kind"].upper()} for r in bas] + [
        {**r, **r["test_metrics"], "model": "PhoBERT", "seed": r["config"]["seed"]} for r in phi
    ]
    names = ["LR", "SVM", "PhoBERT"]
    groups = [[r for r in models if r["model"] == name] for name in names]
    ids = [r["run_id"] for r in models]
    tables["model_comparison"] = [
        {
            k: r.get(k)
            for k in [
                "model",
                "seed",
                "run_id",
                "n_test",
                "exact_match",
                "micro_f1",
                "macro_f1",
                "mentioned_micro_f1",
                "mentioned_macro_f1",
                "latency_p50_ms",
                "latency_p95_ms",
                "checkpoint_sha256",
            ]
        }
        for r in models
    ]
    fig, ax = plt.subplots(figsize=(11, 7.5))
    x = np.arange(3)
    w = 0.2
    for j, key in enumerate(["exact_match", "micro_f1", "macro_f1", "mentioned_micro_f1"]):
        ax.bar(
            x + (j - 1.5) * w, [np.mean([r[key] for r in g]) for g in groups], width=w, label=key
        )
    ax.set_xticks(x, names)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Score")
    ax.legend(fontsize=8)
    save(
        "01_model_comparison",
        "TF-IDF baselines versus PhoBERT",
        "VLSP2018 Restaurant",
        "fixed TEST",
        500,
        "Seed means: exact12state match; flattened4state micro/macro; mentioned36pair micro-F1",
        ids,
        "LR/SVM3seeds; PhoBERT2. Same500reviews; no cross-dataset claim.",
        "Model Comparison",
    )
    fig, axs = plt.subplots(1, 2, figsize=(12, 7.5))
    for r in phi:
        h = list(csv.DictReader((RUNS / r["run_id"] / "logs/history.csv").open(encoding="utf-8")))
        ep = [int(float(v["epoch"])) for v in h]
        for key in ["train_loss", "dev_loss"]:
            axs[0].plot(
                ep, [float(v[key]) for v in h], marker="o", label=f"seed{r['config']['seed']} {key}"
            )
        axs[1].plot(
            ep,
            [float(v["dev_pair_micro_f1"]) for v in h],
            marker="o",
            label=f"seed{r['config']['seed']}",
        )
    axs[0].set_ylabel("Weighted cross-entropy")
    axs[1].set_ylabel("DEV mentioned pair micro-F1")
    [a.set_xlabel("Actual epoch") for a in axs]
    [a.legend(fontsize=8) for a in axs]
    save(
        "02_phobert_training",
        "PhoBERT: genuine epoch curves",
        "VLSP2018 Restaurant",
        "TRAIN / clean DEV",
        "2961 /1252",
        "Logged epoch losses and DEV pair F1; no fabricated steps",
        [r["run_id"] for r in phi],
        "Early stopping;7/6completed epochs. Not interpolated per-step loss.",
        "PhoBERT Training and Hyperparameter Selection",
    )
    fig, ax = plt.subplots(figsize=(13, 8))
    m = np.array(
        [[np.mean([r["per_aspect"][i]["f1"] for r in g]) for i in range(12)] for g in groups]
    )
    im = ax.imshow(m, vmin=0, vmax=1, aspect="auto")
    ax.set_yticks(range(3), names)
    ax.set_xticks(
        range(12), [r["aspect"] for r in models[0]["per_aspect"]], rotation=45, ha="right"
    )
    fig.colorbar(im, ax=ax, label="Mentioned pair F1")
    save(
        "03_aspect_heatmap",
        "Per-aspect F1, not scalar-cell panels",
        "VLSP2018 Restaurant",
        "TEST",
        500,
        "Aspect-specific mentioned-pair micro-F1, mean across seeds",
        ids,
        "Rare polarity/aspect supports limit reliability.",
        "Model Comparison",
    )
    r = next(r for r in phi if r["config"]["seed"] == 42)
    fig, ax = plt.subplots(figsize=(9, 7.5))
    m = np.array(r["test_metrics"]["confusion_matrix"])
    im = ax.imshow(m, cmap="Blues")
    ax.set_xticks(range(4), ["Absent", "Positive", "Negative", "Neutral"])
    ax.set_yticks(range(4), ["Absent", "Positive", "Negative", "Neutral"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Gold")
    for i in range(4):
        for j in range(4):
            ax.text(
                j,
                i,
                str(m[i, j]),
                ha="center",
                va="center",
                color="white" if m[i, j] > m.max() / 2 else "black",
            )
    save(
        "04_confusion_matrix",
        "One confusion-matrix heatmap",
        "VLSP2018 Restaurant",
        "TEST",
        "500reviews /6000correlated slots",
        "Actual four-state count matrix, seed42",
        [r["run_id"]],
        "Slots within a review are correlated; dominant absent state.",
        "Model Comparison",
    )
    trials = [
        load(p)["results"] for p in RUNS.glob("phobert-hyperparameter-search_*/final_manifest.json")
    ]
    tables["phobert_selection"] = [
        {
            "run_id": r["run_id"],
            **{
                k: r["config"][k]
                for k in ["learning_rate", "max_length", "batch_size", "weight_decay", "warmup"]
            },
            "best_dev_pair_f1": r["best_dev_pair_micro_f1"],
            "training_seconds": r["training_seconds"],
        }
        for r in trials
    ]
    fig, ax = plt.subplots(figsize=(12, 7.5))
    ax.bar(range(len(trials)), [r["best_dev_pair_micro_f1"] for r in trials])
    ax.set_xticks(
        range(len(trials)),
        [
            f"LR{r['config']['learning_rate']:g}\nL{r['config']['max_length']} B{r['config']['batch_size']}\nwd{r['config']['weight_decay']} w{r['config']['warmup']}"
            for r in trials
        ],
        fontsize=8,
    )
    ax.set_ylabel("Best clean DEV pair F1")
    save(
        "05_phobert_selection",
        "PhoBERT validation selection",
        "VLSP2018 Restaurant",
        "TRAIN / clean DEV",
        "2961 /1252",
        "Best DEV mentioned pair micro-F1 in8bounded trials",
        [r["run_id"] for r in trials],
        "Max3epochs/trial; staged one-factor search, not global optimum.",
        "PhoBERT Training and Hyperparameter Selection",
    )
    q = load(E / f"{CAMPAIGN}_qwen_before_after_v2.json")
    train = load(E / f"{CAMPAIGN}_qwen_training_v2.json")
    pilots = train["pilot_results"]
    tables["qwen_validation"] = [
        {
            "run_id": r["run_id"],
            **{k: r["config"][k] for k in ["rank", "alpha", "learning_rate", "dropout", "epochs"]},
            "validation_target_loss": r["best_validation_loss"],
            "trainable_parameters": r["trainable_parameters"],
        }
        for r in pilots
    ]
    fig, ax = plt.subplots(figsize=(12, 7.5))
    ax.bar(range(len(pilots)), [r["best_validation_loss"] for r in pilots])
    ax.set_xticks(
        range(len(pilots)),
        [
            f"r{r['config']['rank']} a{r['config']['alpha']}\nLR{r['config']['learning_rate']:g}\ndropout{r['config']['dropout']}"
            for r in pilots
        ],
        fontsize=8,
    )
    ax.set_ylabel("DEV assistant-token loss")
    save(
        "06_qwen_validation",
        "Qwen v2: rank, alpha and learning rate",
        "sql_weak_v2",
        "pilot TRAIN / DEV",
        "64 /16",
        "Best target-token DEV loss in6actual trials",
        [r["run_id"] for r in pilots],
        "Weak authored data; alpha=2rank, not independent alpha sweep. V1invalid.",
        "Qwen Base/Instruct/QLoRA Comparison",
    )
    final = train["selected_adapter"]
    h = [
        json.loads(s)
        for s in (RUNS / final["run_id"] / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    steps = [r for r in h if "gradient_norm" in r]
    epochs = [r for r in h if "epoch" in r]
    fig, axs = plt.subplots(1, 2, figsize=(12, 7.5))
    axs[0].plot(
        [r["step"] for r in steps],
        [r["training_loss"] for r in steps],
        marker=".",
        label="TRAIN epoch cumulative mean",
    )
    axs[0].scatter(
        [r["global_step"] for r in epochs],
        [r["evaluation_loss"] for r in epochs],
        color="orange",
        label="DEV",
    )
    axs[0].set_ylabel("Assistant-token cross-entropy")
    axs[0].legend(fontsize=8)
    axs[1].plot([r["step"] for r in steps], [r["learning_rate"] for r in steps])
    axs[1].set_ylabel("Learning rate")
    [a.set_xlabel("Actual optimizer step") for a in axs]
    save(
        "07_qwen_training",
        "Qwen v2: actual training history",
        "sql_weak_v2",
        "TRAIN / DEV",
        "128 /16",
        "Observed optimizer-step train losses, epoch DEV loss and LR",
        [final["run_id"]],
        "One primary seed; cumulative loss resets each epoch; no invented batch losses.",
        "Qwen Base/Instruct/QLoRA Comparison",
    )
    rep = load(E / f"{CAMPAIGN}_qwen_seed123_evaluation_v2.json")
    qr = [q["before"], q["after"], rep["evaluation"]]
    tables["qwen_test"] = [
        {
            "condition": r["condition"],
            "run_id": r["run_id"],
            "n": 24,
            "execution_correct_count": round(24 * r["execution_correct_over_all_eligible"]),
            "execution_equality": r["execution_correct_over_all_eligible"],
            "select_attempt_coverage": r["model_sql_attempt_coverage"],
            "sqlite_execution_valid": r["sql_syntax_valid"],
            "status": "COMPLETE_LOCAL_CORRECTIVE_EVALUATION",
        }
        for r in qr
    ]
    for name in ["Pretrained base", "Few-shot before", "Few-shot after", "RAG ablations"]:
        tables["qwen_test"].append(
            {
                "condition": name,
                "run_id": "see classification inventory",
                "n": None,
                "execution_correct_count": None,
                "execution_equality": None,
                "select_attempt_coverage": None,
                "sqlite_execution_valid": None,
                "status": "INCOMPLETE ACCEPTANCE - no PASS claim",
            }
        )
    fig, axs = plt.subplots(1, 2, figsize=(12, 7.5))
    axs[0].bar(range(3), [r["execution_correct_over_all_eligible"] for r in qr])
    axs[0].set_xticks(range(3), ["Untuned", "QLoRA seed42", "QLoRA seed123"])
    axs[0].set_ylim(0, 1)
    axs[0].set_ylabel("Execution equality /all24")
    for i in range(3):
        axs[0].text(i, 0.04, "0/24", ha="center")
    x = np.arange(3)
    axs[1].bar(
        x - 0.16,
        [r["model_sql_attempt_coverage"] for r in qr],
        width=0.32,
        label="SELECT attempt coverage",
    )
    axs[1].bar(x + 0.16, [r["sql_syntax_valid"] for r in qr], width=0.32, label="SQLite executable")
    axs[1].set_xticks(x, ["Untuned", "Seed42", "Seed123"])
    axs[1].set_ylim(0, 1)
    axs[1].legend(fontsize=8)
    save(
        "08_qwen_test",
        "Qwen v2: preserve the negative result",
        "sql_weak_v2",
        "locked corrective TEST",
        "24cases /2realized families",
        "Result equality over all eligible questions; SQLite executable is NOT grammar-only parsing",
        [r["run_id"] for r in qr],
        "V1invalid; corrective TEST, not pristine/human QA. 12untuned cases match only after output-case normalization; official0/24 unchanged. Cap96.",
        "RAG and SQL Evaluation",
    )
    retrieval = load(E / f"{CAMPAIGN}_retrieval_results.json")
    tables["retrieval"] = [
        {
            k: r[k]
            for k in [
                "scheme",
                "mode",
                "n_queries",
                "recall_at_10",
                "hit_at_10",
                "mrr",
                "ndcg_at_10",
                "chunks",
                "over_limit_chunks",
                "run_id",
            ]
        }
        for r in retrieval
    ]
    selected = [r for r in retrieval if r["scheme"] == "review"]
    fig, ax = plt.subplots(figsize=(11, 7.5))
    x = np.arange(3)
    w = 0.23
    for j, key in enumerate(["recall_at_10", "mrr", "ndcg_at_10"]):
        ax.bar(x + (j - 1) * w, [r[key] for r in selected], width=w, label=key)
    ax.set_xticks(x, [r["mode"] for r in selected])
    ax.set_ylim(0, 1)
    ax.legend()
    ax.set_ylabel("Macro mean over36derived queries")
    save(
        "09_retrieval",
        "BM25 versus Dense versus Hybrid",
        "VLSP human-aspect-derived closed pool",
        "TEST corpus",
        "500reviews /36queries",
        "Review-level Recall@10, MRR and nDCG@10",
        [r["run_id"] for r in selected],
        "Not full-corpus Foody recall or independent query gold; Hybrid superiority not established.",
        "Retrieval and Chunking",
    )
    selected = [r for r in retrieval if r["mode"] == "hybrid"]
    fig, axs = plt.subplots(1, 2, figsize=(13, 7.5))
    x = np.arange(len(selected))
    axs[0].bar(x, [r["chunks"] for r in selected])
    axs[0].set_ylabel("Stored TEST chunks")
    axs[1].bar(x, [r["over_limit_chunks"] / r["chunks"] for r in selected])
    axs[1].set_ylabel("Fraction over encoder128 limit")
    axs[1].set_ylim(0, 1)
    [a.set_xticks(x, [r["scheme"] for r in selected], rotation=35, ha="right") for a in axs]
    save(
        "10_chunking",
        "Chunking cost and truncation",
        "VLSP derived-query experiment",
        "TEST corpus",
        500,
        "Chunk count and over-limit chunk fraction under actual128-token encoder",
        [r["run_id"] for r in selected],
        "Windows count content tokens plus2specials;256/512windows still truncate. Cache timings not fresh indexing latency.",
        "Retrieval and Chunking",
    )
    fig, axs = plt.subplots(1, 2, figsize=(12, 7.5))
    axs[0].bar(["Untuned v2", "FT seed42", "FT seed123"], [0, 0, 0])
    axs[0].set_ylim(0, 1)
    axs[0].set_title("NEW weak SQLite test24")
    axs[0].set_ylabel("Execution equality")
    for i in range(3):
        axs[0].text(i, 0.05, "0/24", ha="center")
    axs[1].bar(["Sales\n25/25", "Cross\n24/25", "Raw SQL\n7/15"], [1, 24 / 25, 7 / 15])
    axs[1].set_ylim(0, 1)
    axs[1].set_title("HISTORICAL, separate cohorts")
    save(
        "11_sql_fallback",
        "Raw generation versus verified fallback",
        "v2weak proxy + historical frozen50",
        "separate NEW / HISTORICAL",
        "24each; Sales25 /Cross25 /raw15",
        "Historical functional acceptance differs from conditional raw model SQL success",
        [r["run_id"] for r in qr],
        "Historical live stack NOT rerun. Different datasets/denominators. C19unresolved.",
        "RAG and SQL Evaluation",
    )
    fig, axs = plt.subplots(1, 2, figsize=(12, 7.5))
    axs[0].bar(names, [np.mean([r["latency_p50_ms"] for r in g]) for g in groups])
    axs[0].set_ylabel("Batch1 model p50 milliseconds")
    axs[0].set_title("CPU linear models /GPU PhoBERT")
    for r, label in zip(qr, ["Untuned", "Seed42", "Seed123"], strict=False):
        pred = load(ROOT / f"experiments/predictions/{CAMPAIGN}/{r['run_id']}.json")
        axs[1].hist([p["output_tokens"] for p in pred], bins=8, alpha=0.45, label=label)
    axs[1].set_xlabel("Generated tokens, cap96")
    axs[1].set_ylabel("Question count")
    axs[1].legend(fontsize=8)
    save(
        "12_system_latency_tokens",
        "Latency and token statistics with boundaries",
        "VLSP TEST +sql_weak_v2",
        "TEST",
        "500perclassifier /24perSQLcondition",
        "Observed batch1 model latency and actual output lengths",
        ids + [r["run_id"] for r in qr],
        "Different CPU/GPU hardware; excludes segmentation/network/SQL/cleanup. No service SLO claim.",
        "System Performance and MLOps",
    )
    tables["system"] = [
        {
            "measurement": "Classifier latency",
            "scope": "VLSP500, model-only; CPU versus GPU",
            "status": "MEASURED_NOT_EQUAL_HARDWARE",
        },
        {
            "measurement": "SQL output budget",
            "scope": "96generated tokens; cap hits diagnosed separately",
            "status": "MEASURED",
        },
        {
            "measurement": "Docker/live/cloud/Colab acceptance",
            "scope": "Not executed in this cleanup task",
            "status": "SKIPPED",
        },
        {
            "measurement": "Historical C19",
            "scope": "Cancellation-only citation cannot support food quality",
            "status": "UNRESOLVED_SEMANTIC_FAILURE",
        },
    ]
    for key, rows in tables.items():
        csv_write(OUT / (key + ".csv"), rows)
    write(OUT / "figure_manifest.json", manifest)
    write(OUT / "comparison_tables.json", tables)
    print(
        json.dumps(
            {
                "figure_pairs": len(manifest),
                "comparison_tables": len(tables),
                "training_inference_indexing_started": False,
            }
        )
    )


if __name__ == "__main__":
    main()

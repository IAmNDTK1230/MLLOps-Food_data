"""Figures and paired inference from actual prediction ledgers, never invented curves."""

import csv
import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    csv_write,
    finish,
    metric,
    run_start,
    sha,
    write,
)

OUT = ROOT / "experiments/reports/figures"
OUT.mkdir(parents=True, exist_ok=True)
EVAL = ROOT / "experiments/evaluations"
RUNS = ROOT / "experiments/runs" / CAMPAIGN


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    bases = load(EVAL / f"{CAMPAIGN}_baseline_results.json")
    phis = load(EVAL / f"{CAMPAIGN}_phobert_results.json")
    rows = [{**r, "model": r["kind"].upper()} for r in bases] + [
        {**r, **r["test_metrics"], "model": "PhoBERT", "seed": r["config"]["seed"]} for r in phis
    ]
    figures = []
    table = []
    for r in rows:
        table.append(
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
                    "training_seconds",
                    "latency_p50_ms",
                    "latency_p95_ms",
                    "checkpoint_sha256",
                ]
            }
        )
    csv_write(ROOT / "experiments/reports/tables/sentiment_comparison.csv", table)
    plt.rcParams.update({"font.size": 10, "figure.dpi": 150, "savefig.bbox": "tight"})

    def save(number, title, scope, runids, interpretation, limitation):
        stem = f"F{number:02d}"
        fig = plt.gcf()
        fig.suptitle(f"{stem}. {title}", fontsize=12)
        for extension in ["png", "svg"]:
            fig.savefig(OUT / f"{stem}.{extension}")
        plt.close(fig)
        figures.append(
            {
                "figure": stem,
                "title": title,
                "dataset_split_n_conditions": scope,
                "run_ids": runids,
                "interpretation": interpretation,
                "limitation": limitation,
                "files": [str((OUT / f"{stem}.{e}").relative_to(ROOT)) for e in ["png", "svg"]],
            }
        )

    names = ["LR", "SVM", "PhoBERT"]
    groups = [[r for r in rows if r["model"] == n] for n in names]
    ids = [r["run_id"] for r in rows]
    plt.figure(figsize=(7, 4))
    means = [np.mean([r["mentioned_micro_f1"] for r in g]) for g in groups]
    std = [np.std([r["mentioned_micro_f1"] for r in g], ddof=1) for g in groups]
    plt.bar(names, means, yerr=std, capsize=5)
    plt.ylabel("Mentioned aspect + polarity micro-F1")
    plt.ylim(0, 1)
    save(
        1,
        "Fixed-test model comparison",
        "VLSP TEST n=500; LR/SVM 3 seeds, PhoBERT 2; clean DEV selection; error bars sample SD",
        ids,
        "New PhoBERT exceeds both classical baselines on this fixed task.",
        "Two neural seeds; deterministic classical seeds do not establish broad robustness.",
    )
    fig, axs = plt.subplots(1, 3, figsize=(12, 4))
    for ax, key in zip(axs, ["exact_match", "micro_f1", "macro_f1"], strict=False):
        ax.bar(names, [np.mean([r[key] for r in g]) for g in groups])
        ax.set_title(key)
        ax.set_ylim(0, 1)
    save(
        2,
        "Metric definitions change apparent performance",
        "VLSP TEST n=500; same 8 final runs",
        ids,
        "Slot micro-F1 includes the dominant not-mentioned state; pair F1 excludes it.",
        "Slot macro-F1 averages four states after flattening 6000 slots; pair macro-F1 averages 36 binary aspect-polarity labels.",
    )
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    for r in phis:
        p = RUNS / r["run_id"] / "logs/history.csv"
        history = list(csv.DictReader(p.open(encoding="utf-8")))
        epochs = [int(float(x["epoch"])) for x in history]
        for key in ["train_loss", "dev_loss"]:
            axs[0].plot(
                epochs,
                [float(x[key]) for x in history],
                marker="o",
                label=f"seed {r['config']['seed']} {key}",
            )
        axs[1].plot(
            epochs,
            [float(x["learning_rate"]) for x in history],
            marker="o",
            label=f"seed {r['config']['seed']}",
        )
    axs[0].set_ylabel("Weighted cross-entropy")
    axs[1].set_ylabel("Learning rate")
    [a.set_xlabel("Epoch (actual logged points)") for a in axs]
    [a.legend(fontsize=7) for a in axs]
    save(
        3,
        "PhoBERT loss and learning rate",
        "VLSP TRAIN2961 / clean DEV1252; full FP32; epochs actually completed",
        [r["run_id"] for r in phis],
        "Best checkpoint uses DEV pair F1; training can continue beyond the best epoch.",
        "Epoch-level loss/LR only; no fabricated per-step interpolation.",
    )
    fig, ax = plt.subplots(figsize=(10, 4))
    aspect_names = [x["aspect"] for x in rows[0]["per_aspect"]]
    matrix = np.array(
        [[np.mean([r["per_aspect"][a]["f1"] for r in g]) for a in range(12)] for g in groups]
    )
    im = ax.imshow(matrix, vmin=0, vmax=1, aspect="auto")
    ax.set_yticks(range(3), names)
    ax.set_xticks(range(12), aspect_names, rotation=60, ha="right")
    fig.colorbar(im, ax=ax, label="Mentioned pair F1 per aspect")
    save(
        4,
        "Per-aspect performance",
        "VLSP TEST n=500; per-aspect scorer F1 averaged over seeds",
        ids,
        "Aspect difficulty varies strongly.",
        "Rare negative/neutral labels have high uncertainty.",
    )
    fig, axs = plt.subplots(1, 3, figsize=(12, 4))
    for ax, g, name in zip(axs, groups, names, strict=False):
        m = np.asarray(g[0]["confusion_matrix"])
        im = ax.imshow(m, cmap="Blues")
        ax.set_title(name + " seed42")
        ax.set_xticks(range(4), ["none", "pos", "neg", "neu"], rotation=45)
        ax.set_yticks(range(4), ["none", "pos", "neg", "neu"])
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
                    fontsize=8,
                )
    save(
        5,
        "Aggregated slot confusion",
        "VLSP TEST500 x12 slots; predeclared seed42 per model",
        [g[0]["run_id"] for g in groups],
        "Dominant absent aspects can hide missed mentions.",
        "6000 aspect slots are correlated within 500 reviews.",
    )
    trials = []
    for p in RUNS.glob("phobert-hyperparameter-search_*/final_manifest.json"):
        trials.append(load(p)["results"])
    plt.figure(figsize=(11, 4))
    for i, r in enumerate(trials):
        c = r["config"]
        plt.scatter(
            r["training_seconds"],
            r["best_dev_pair_micro_f1"],
            label=f"T{i + 1}: LR={c['learning_rate']:g}, L={c['max_length']}, B={c['batch_size']}, wd={c['weight_decay']}, warmup={c['warmup']}",
        )
        plt.annotate(
            f"T{i + 1}",
            (r["training_seconds"], r["best_dev_pair_micro_f1"]),
            xytext=(3, 5 if i % 2 else -12),
            textcoords="offset points",
            fontsize=8,
        )
    plt.legend(loc="center left", bbox_to_anchor=(1, 0.5), fontsize=8)
    plt.xlabel("Training seconds")
    plt.ylabel("Best clean DEV pair F1")
    save(
        6,
        "Staged PhoBERT validation search",
        "VLSP TRAIN2961 / clean DEV1252; 8 bounded max3-epoch trials",
        [r["run_id"] for r in trials],
        "Configuration selected on DEV only.",
        "Staged one-factor search is not an exhaustive factorial optimum.",
    )
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    for g, n in zip(groups, names, strict=False):
        axs[0].scatter(
            np.mean([r["latency_p50_ms"] for r in g]),
            np.mean([r["mentioned_micro_f1"] for r in g]),
            label=n,
        )
        axs[1].scatter(
            np.mean([(ROOT / r["checkpoint"]).stat().st_size / 1024**2 for r in g]),
            np.mean([r["mentioned_micro_f1"] for r in g]),
            label=n,
        )
    axs[0].set_xlabel("Batch1 p50 model latency (ms)")
    axs[1].set_xlabel("Serialized checkpoint MiB")
    [a.set_ylabel("Test pair micro-F1") for a in axs]
    [a.legend() for a in axs]
    save(
        7,
        "Measured cost and predictive quality",
        "VLSP TEST500; presegmented inputs; classical CPU versus PhoBERT RTX3060",
        ids,
        "Neural accuracy has a larger model footprint.",
        "Hardware differs; excludes segmentation, network and production overhead; not an equal-hardware benchmark.",
    )
    # Paired bootstrap uses the same review indices and a predeclared seed, not independent CIs.
    predictions = ROOT / "experiments/predictions" / CAMPAIGN
    phi = load(predictions / (phis[0]["run_id"] + ".json"))
    gold = np.asarray(phi["gold"])

    def counts(pred):
        pred = np.asarray(pred)
        return np.stack(
            [
                ((gold == pred) & (gold > 0)).sum(1),
                ((pred > 0) & (pred != gold)).sum(1),
                ((gold > 0) & (pred != gold)).sum(1),
            ],
            axis=1,
        )

    def f1(c, ix):
        tp, fp, fn = c[ix].sum(0)
        return 2 * tp / (2 * tp + fp + fn)

    stats = []
    rng = np.random.default_rng(20261124)
    ixs = rng.integers(0, 500, (5000, 500))
    a = counts(phi["predictions"])
    for kind in ["lr", "svm"]:
        bdata = load(predictions / f"{kind}_seed42.json")
        assert bdata["row_ids"] == phi["row_ids"] and bdata["gold"] == phi["gold"]
        b = counts(bdata["predictions"])
        delta = [f1(a, i) - f1(b, i) for i in ixs]
        stats.append(
            {
                "comparison": "PhoBERT seed42 minus " + kind.upper() + " seed42",
                "n": 500,
                "delta_pair_micro_f1": f1(a, np.arange(500)) - f1(b, np.arange(500)),
                "ci95_low": float(np.percentile(delta, 2.5)),
                "ci95_high": float(np.percentile(delta, 97.5)),
                "bootstrap_repetitions": 5000,
                "bootstrap_seed": 20261124,
                "independence": "Review-level paired resampling; not independent aspect slots; no p-value claimed",
            }
        )
    write(EVAL / f"{CAMPAIGN}_paired_statistics.json", stats)
    plt.figure(figsize=(7, 4))
    x = np.arange(len(stats))
    d = np.array([r["delta_pair_micro_f1"] for r in stats])
    plt.errorbar(
        x,
        d,
        yerr=[d - [r["ci95_low"] for r in stats], [r["ci95_high"] for r in stats] - d],
        fmt="o",
        capsize=6,
    )
    plt.axhline(0, color="black", lw=1)
    plt.xticks(x, ["PhoBERT − LR", "PhoBERT − SVM"])
    plt.ylabel("Pair micro-F1 difference, paired 95% CI")
    save(
        8,
        "Paired fixed-test uncertainty",
        "VLSP TEST500; seed42 predeclared; 5000 review bootstraps; percentile95%",
        ids,
        "Intervals quantify this fixed-test paired difference.",
        "Not population-wide or independent multi-dataset evidence; no multiple-test p-value claim.",
    )
    qp = EVAL / f"{CAMPAIGN}_qwen_before_after_v2.json"
    if qp.exists():
        q = load(qp)
        b = q["before"]
        a = q["after"]
        p = q["pilot_results"]
        plt.figure(figsize=(7, 4))
        plt.bar(
            ["Instruct before", "Instruct + weak QLoRA"],
            [b["execution_correct_over_all_eligible"], a["execution_correct_over_all_eligible"]],
        )
        plt.ylim(0, 1)
        plt.ylabel("Execution equality on all 24 eligible SQL questions")
        save(
            9,
            "Qwen controlled before / after",
            "Weak SQL TEST24; same pinned Instruct NF4/FP16 framework and deterministic decoding",
            [b["run_id"], a["run_id"]],
            "Use measured difference; no assumption fine-tuning must improve.",
            "Weak SQL-only SQLite proxy; not human QA, full Foody SQL or PostgreSQL acceptance.",
        )
        plt.figure(figsize=(8, 4))
        plt.scatter(range(len(p)), [r["best_validation_loss"] for r in p])
        plt.xticks(
            range(len(p)),
            [
                f"r{r['config']['rank']} lr{r['config']['learning_rate']:g} d{r['config']['dropout']}"
                for r in p
            ],
            rotation=35,
            ha="right",
        )
        plt.ylabel("Validation target-token loss")
        save(
            10,
            "LoRA staged hyperparameter search",
            "Weak SQL TRAIN pilot64 / DEV16; one epoch, seed42",
            [r["run_id"] for r in p],
            "Select configuration using validation loss, never TEST execution rate.",
            "Bounded sequential search and tiny weak dataset; no claim of optimal rank or general SQL quality.",
        )
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for r, label in [(b, "before"), (a, "after")]:
            pred = load(predictions / (r["run_id"] + ".json"))
            axs[0].hist([x["latency_ms"] / 1000 for x in pred], bins=8, alpha=0.5, label=label)
            axs[1].hist([x["output_tokens"] for x in pred], bins=8, alpha=0.5, label=label)
        axs[0].set_xlabel("Generation seconds")
        axs[1].set_xlabel("Generated tokens")
        [ax.legend() for ax in axs]
        save(
            11,
            "Actual Qwen output length and latency",
            "Weak SQL TEST24 per condition; RTX3060; max96 output tokens",
            [b["run_id"], a["run_id"]],
            "Latency depends on generated length.",
            "No concurrent production stack; not service p95.",
        )
    rp = EVAL / f"{CAMPAIGN}_retrieval_results.json"
    if rp.exists():
        retrieval = load(rp)
        schemes = list(dict.fromkeys(r["scheme"] for r in retrieval))
        fig, axs = plt.subplots(1, 3, figsize=(12, 4))
        for mode in ["bm25", "dense", "hybrid"]:
            v = [
                next(r for r in retrieval if r["scheme"] == s and r["mode"] == mode)
                for s in schemes
            ]
            for ax, key in zip(axs, ["recall_at_10", "mrr", "ndcg_at_10"], strict=False):
                ax.plot(range(len(v)), [r[key] for r in v], marker="o", label=mode)
                ax.set_title(key)
                ax.set_xticks(range(len(v)), schemes, rotation=45)
                ax.legend(fontsize=7)
        save(
            12,
            "Retrieval / chunking fixed-test proxy",
            "VLSP TEST corpus500; up to36 aspect/polarity-derived template queries; DEV-only RRF tuning",
            [r["run_id"] for r in retrieval],
            "Long windows are truncated by the real 128-token encoder.",
            "Closed-pool derived judgments; not independent human query gold or full-corpus Foody recall.",
        )
        plt.figure(figsize=(8, 4))
        v = [r for r in retrieval if r["mode"] == "hybrid"]
        plt.scatter(
            [r["chunks"] for r in v],
            [r["ndcg_at_10"] for r in v],
            s=[40 + 100 * r["over_limit_chunks"] / r["chunks"] for r in v],
        )
        for i, r in enumerate(v):
            plt.scatter(
                r["chunks"],
                r["ndcg_at_10"],
                marker=["o", "s", "^", "D", "v", "P", "X"][i],
                facecolors="none",
                edgecolors=f"C{i}",
                s=80,
                label=r["scheme"],
            )
        plt.legend(loc="center left", bbox_to_anchor=(1, 0.5), fontsize=8)
        plt.xlabel("TEST chunk count (storage / retrieval cost proxy)")
        plt.ylabel("nDCG@10")
        save(
            13,
            "Overlap cost versus derived-query ranking",
            "Same retrieval TEST500; point size reflects truncated chunk fraction",
            [r["run_id"] for r in v],
            "Overlap costs more vectors; benefit must be measured.",
            "Embedding timings include cache hits and cannot be treated as fresh indexing latency.",
        )
    write(ROOT / "experiments/reports/figure_manifest.json", figures)
    folder, done = run_start(
        "statistical-analysis",
        {
            "review_bootstrap": 5000,
            "seed": 20261124,
            "neural_seed_for_paired_comparison": 42,
            "figure_manifest_sha256": sha(ROOT / "experiments/reports/figure_manifest.json"),
        },
        {
            "dataset": "VLSP2018 Restaurant",
            "test_rows": 500,
            "prediction_sha256": sha(predictions / (phis[0]["run_id"] + ".json")),
        },
    )
    if not done:
        metric(folder, {"paired_comparisons": len(stats), "figure_count": len(figures)})
        finish(
            folder,
            {"paired_comparisons": len(stats), "figure_count": len(figures)},
            [EVAL / f"{CAMPAIGN}_paired_statistics.json"],
        )
    print(json.dumps({"figures": len(figures), "paired_comparisons": stats}))


if __name__ == "__main__":
    main()

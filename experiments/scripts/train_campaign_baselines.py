"""Bounded dev-only search; selected models evaluated once per fixed seed."""

import os

os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
import json
import time

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    bootstrap_pair_ci,
    csv_write,
    data,
    finish,
    metric,
    run_start,
    sha,
    write,
)
from src.experiments.absa.metrics import score

TRIALS = [
    {
        "name": "unigram",
        "ngram_range": [1, 1],
        "min_df": 2,
        "max_df": 1.0,
        "max_features": 30000,
        "C": 1.0,
        "class_weight": "balanced",
    },
    {
        "name": "bigram_c05",
        "ngram_range": [1, 2],
        "min_df": 2,
        "max_df": 1.0,
        "max_features": 30000,
        "C": 0.5,
        "class_weight": "balanced",
    },
    {
        "name": "bigram_c1",
        "ngram_range": [1, 2],
        "min_df": 2,
        "max_df": 1.0,
        "max_features": 30000,
        "C": 1.0,
        "class_weight": "balanced",
    },
    {
        "name": "bigram_c2",
        "ngram_range": [1, 2],
        "min_df": 2,
        "max_df": 1.0,
        "max_features": 30000,
        "C": 2.0,
        "class_weight": "balanced",
    },
    {
        "name": "unweighted",
        "ngram_range": [1, 2],
        "min_df": 2,
        "max_df": 1.0,
        "max_features": 30000,
        "C": 1.0,
        "class_weight": None,
    },
    {
        "name": "compact_vocab",
        "ngram_range": [1, 2],
        "min_df": 3,
        "max_df": 0.98,
        "max_features": 15000,
        "C": 1.0,
        "class_weight": "balanced",
    },
]


def fit(kind, cfg, seed, texts, y):
    vec = TfidfVectorizer(
        ngram_range=tuple(cfg["ngram_range"]),
        min_df=cfg["min_df"],
        max_df=cfg["max_df"],
        max_features=cfg["max_features"],
        sublinear_tf=True,
    )
    x = vec.fit_transform(texts)
    heads = []
    for a in range(12):
        if len(np.unique(y[:, a])) == 1:
            head = DummyClassifier(strategy="constant", constant=int(y[0, a]))
        elif kind == "lr":
            head = LogisticRegression(
                C=cfg["C"], class_weight=cfg["class_weight"], max_iter=1500, random_state=seed
            )
        else:
            head = LinearSVC(
                C=cfg["C"],
                class_weight=cfg["class_weight"],
                max_iter=10000,
                random_state=seed,
                dual="auto",
            )
        head.fit(x, y[:, a])
        heads.append(head)
    return {"tfidf": vec, "heads": heads}


def predict(model, texts):
    x = model["tfidf"].transform(texts)
    return np.stack([h.predict(x) for h in model["heads"]], axis=1)


def main():
    rows, texts, clean, protocol = data()
    y = np.array([r["labels"] for r in rows["train"]])
    dev_y = np.array([rows["dev"][i]["labels"] for i in clean])
    dev_text = [texts["dev"][i] for i in clean]
    write(
        ROOT / "experiments/configs/baselines/bounded_search.json",
        {
            "trials": TRIALS,
            "seeds": [42, 123, 2026],
            "selection": "Clean DEV mentioned pair micro-F1, no test tuning",
        },
        immutable=True,
    )
    final = []
    for kind in ["lr", "svm"]:
        trial_rows = []
        for cfg in TRIALS:
            folder, done = run_start(
                "baseline-retraining", dict(kind=kind, seed=42, phase="validation", **cfg), protocol
            )
            if done:
                r = json.loads((folder / "final_manifest.json").read_text())["results"]
            else:
                started = time.perf_counter()
                model = fit(kind, cfg, 42, texts["train"], y)
                pred = predict(model, dev_text)
                measured = score(dev_y, pred)
                r = {
                    "kind": kind,
                    **cfg,
                    "validation_mentioned_micro_f1": measured["mentioned_micro_f1"],
                    "validation_macro_f1": measured["macro_f1"],
                    "validation_exact_match": measured["exact_match"],
                    "seconds": time.perf_counter() - started,
                    "selection_n": len(clean),
                    "vocabulary_size": len(model["tfidf"].vocabulary_),
                }
                metric(folder, r)
                finish(folder, r)
                del model
            trial_rows.append(r)
            print(
                json.dumps(
                    {
                        "kind": kind,
                        "trial": cfg["name"],
                        "dev_pair_f1": r["validation_mentioned_micro_f1"],
                    }
                ),
                flush=True,
            )
        selected = max(trial_rows, key=lambda r: r["validation_mentioned_micro_f1"])
        chosen = next(c for c in TRIALS if c["name"] == selected["name"])
        write(
            ROOT / f"experiments/manifests/{CAMPAIGN}_{kind}_selection.json",
            {"selected": chosen, "validation_trials": trial_rows, "test_used_for_selection": False},
            immutable=True,
        )
        for seed in [42, 123, 2026]:
            folder, done = run_start(
                "baseline-retraining",
                dict(kind=kind, seed=seed, phase="locked-test", **chosen),
                protocol,
            )
            if done:
                r = json.loads((folder / "final_manifest.json").read_text())["results"]
                final.append(r)
                continue
            started = time.perf_counter()
            model = fit(kind, chosen, seed, texts["train"], y)
            checkpoint = ROOT / f"experiments/checkpoints/{CAMPAIGN}/{kind}_seed{seed}/model.joblib"
            checkpoint.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(model, checkpoint)
            train_seconds = time.perf_counter() - started
            predict(model, texts["train"][:3])
            pred = []
            latencies = []
            for text in texts["test"]:
                started = time.perf_counter()
                pred.append(predict(model, [text])[0])
                latencies.append((time.perf_counter() - started) * 1000)
            gold = np.array([r["labels"] for r in rows["test"]])
            pred = np.array(pred)
            r = score(gold, pred)
            r.update(
                kind=kind,
                seed=seed,
                checkpoint=str(checkpoint.relative_to(ROOT)),
                checkpoint_sha256=sha(checkpoint),
                training_seconds=train_seconds,
                artifact_bytes=checkpoint.stat().st_size,
                latency_p50_ms=float(np.percentile(latencies, 50)),
                latency_p95_ms=float(np.percentile(latencies, 95)),
                ci_mentioned_micro_f1=bootstrap_pair_ci(gold, pred),
                selected_config=chosen,
                run_id=folder.name,
            )
            prediction = ROOT / f"experiments/predictions/{CAMPAIGN}/{kind}_seed{seed}.json"
            write(
                prediction,
                {
                    "row_ids": [f"test:{i}" for i in range(len(gold))],
                    "gold": gold.tolist(),
                    "predictions": pred.tolist(),
                    "latencies_ms": latencies,
                    "no_raw_text": True,
                },
                immutable=True,
            )
            metric(
                folder,
                {
                    k: r[k]
                    for k in [
                        "micro_f1",
                        "macro_f1",
                        "mentioned_micro_f1",
                        "mentioned_macro_f1",
                        "exact_match",
                        "training_seconds",
                        "latency_p50_ms",
                        "latency_p95_ms",
                    ]
                },
            )
            finish(folder, r, [checkpoint, prediction])
            final.append(r)
            del model
            print(
                json.dumps(
                    {"completed": folder.name, "test_pair_micro_f1": r["mentioned_micro_f1"]}
                ),
                flush=True,
            )
    write(ROOT / f"experiments/evaluations/{CAMPAIGN}_baseline_results.json", final)
    csv_write(
        ROOT / "experiments/reports/tables/baseline_results.csv",
        [
            {
                k: r[k]
                for k in [
                    "kind",
                    "seed",
                    "exact_match",
                    "micro_f1",
                    "macro_f1",
                    "mentioned_micro_f1",
                    "mentioned_macro_f1",
                    "training_seconds",
                    "latency_p50_ms",
                    "latency_p95_ms",
                    "artifact_bytes",
                    "checkpoint_sha256",
                    "run_id",
                ]
            }
            for r in final
        ],
    )


if __name__ == "__main__":
    main()

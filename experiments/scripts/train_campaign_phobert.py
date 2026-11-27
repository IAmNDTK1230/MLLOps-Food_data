"""Sequential bounded PhoBERT validation trials; all output paths are versioned."""

import gc
import json
import time

import numpy as np
import torch

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    bootstrap_pair_ci,
    data,
    finish,
    metric,
    run_start,
    sha,
    write,
)
from src.experiments.absa.metrics import score
from src.experiments.phobert import train as engine
from src.experiments.phobert.model import PhoBERTABSA, tokenizer


def trial(cfg, rows, texts, protocol, phase="validation"):
    folder, done = run_start(
        "phobert-hyperparameter-search" if phase == "validation" else "phobert-final", cfg, protocol
    )
    if done:
        return json.loads((folder / "final_manifest.json").read_text())["results"]
    engine.ROOT = folder
    engine.MODEL = ROOT / "experiments/checkpoints" / CAMPAIGN / folder.name
    old_clip = torch.nn.utils.clip_grad_norm_
    step = [0]

    def clip(*args, **kwargs):
        value = old_clip(*args, **kwargs)
        step[0] += 1
        if step[0] % 50 == 0:
            metric(
                folder,
                {
                    "gradient_norm": float(value),
                    "gpu_allocated_bytes": torch.cuda.memory_allocated(),
                    "gpu_peak_bytes": torch.cuda.max_memory_allocated(),
                },
                step[0],
            )
        return value

    torch.nn.utils.clip_grad_norm_ = clip
    try:
        artifact, result = engine.train(rows, texts, protocol, cfg, device="cuda", resume=True)
        import csv

        history = list(csv.DictReader((folder / "logs/history.csv").open(encoding="utf-8")))
        for row in history:
            metric(folder, {k: float(v) for k, v in row.items()}, int(row["epoch"]))
        result.update(
            checkpoint=str(artifact.relative_to(ROOT)),
            checkpoint_sha256=sha(artifact),
            run_id=folder.name,
            peak_gpu_bytes=torch.cuda.max_memory_allocated(),
            phase=phase,
        )
        if phase == "final":
            model = PhoBERTABSA(pretrained=False)
            model.load_state_dict(torch.load(artifact, map_location="cpu", weights_only=True))
            model.to("cuda").eval()
            tok = tokenizer()
            pred = []
            latencies = []
            with torch.inference_mode():
                for text in texts["test"]:
                    encoded = tok(
                        text, return_tensors="pt", max_length=cfg["max_length"], truncation=True
                    )
                    torch.cuda.synchronize()
                    started = time.perf_counter()
                    logits = model(**{k: v.to("cuda") for k, v in encoded.items()})
                    torch.cuda.synchronize()
                    latencies.append((time.perf_counter() - started) * 1000)
                    pred.append(logits.argmax(-1)[0].cpu().tolist())
            gold = np.array([r["labels"] for r in rows["test"]])
            measured = score(gold, pred)
            result.update(
                test_metrics=measured,
                latency_p50_ms=float(np.percentile(latencies, 50)),
                latency_p95_ms=float(np.percentile(latencies, 95)),
                ci_mentioned_micro_f1=bootstrap_pair_ci(gold, pred),
            )
            path = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.json"
            write(
                path,
                {
                    "row_ids": [f"test:{i}" for i in range(len(gold))],
                    "gold": gold.tolist(),
                    "predictions": pred,
                    "latencies_ms": latencies,
                    "no_raw_text": True,
                },
                immutable=True,
            )
            metric(
                folder,
                {
                    k: measured[k]
                    for k in [
                        "exact_match",
                        "micro_f1",
                        "macro_f1",
                        "mentioned_micro_f1",
                        "mentioned_macro_f1",
                    ]
                },
            )
            del model
        finish(folder, result, [artifact])
        return result
    except Exception as error:
        write(
            folder / "failure.json",
            {
                "status": "FAILED",
                "error_type": type(error).__name__,
                "message": str(error)[:500],
                "production_paths_written": False,
            },
        )
        raise
    finally:
        torch.nn.utils.clip_grad_norm_ = old_clip
        gc.collect()
        torch.cuda.empty_cache()


def main():
    assert torch.cuda.is_available(), "GPU required; never silently run full neural sweep on CPU"
    torch.cuda.set_per_process_memory_fraction(0.88, 0)
    rows, texts, clean, protocol = data()
    selection_rows = {**rows, "dev": [rows["dev"][i] for i in clean]}
    selection_text = {**texts, "dev": [texts["dev"][i] for i in clean]}
    base = {**engine.DEFAULT, "epochs": 3, "batch_size": 8, "max_length": 128, "seed": 42}
    candidates = [{**base, "learning_rate": lr} for lr in [1e-5, 2e-5, 3e-5, 5e-5]]
    write(
        ROOT / "experiments/configs/phobert/staged_search.json",
        {
            "screen": candidates,
            "next_stage": "One-factor sequence length/batch/weight decay/warmup variants around selected LR, all max 3 epochs",
            "selection": "Clean original DEV mentioned pair micro-F1",
            "final_epochs": 8,
            "final_seeds": [42, 123],
            "test_selection": False,
        },
        immutable=True,
    )
    results = []
    for cfg in candidates:
        r = trial(cfg, selection_rows, selection_text, protocol)
        results.append(r)
        print(
            json.dumps({"trial": r["run_id"], "best_dev": r["best_dev_pair_micro_f1"]}), flush=True
        )
    winner = max(results, key=lambda r: r["best_dev_pair_micro_f1"])["config"]
    follow = [
        {**winner, "max_length": 256},
        {**winner, "batch_size": 16},
        {**winner, "weight_decay": 0.0},
        {**winner, "warmup": 0.05},
    ]
    for cfg in follow:
        try:
            r = trial(cfg, selection_rows, selection_text, protocol)
            results.append(r)
            print(
                json.dumps({"trial": r["run_id"], "best_dev": r["best_dev_pair_micro_f1"]}),
                flush=True,
            )
        except torch.cuda.OutOfMemoryError:
            print(
                "Measured capacity failure recorded; no blind retry of that candidate", flush=True
            )
    selected = max(results, key=lambda r: r["best_dev_pair_micro_f1"])["config"]
    write(
        ROOT / f"experiments/manifests/{CAMPAIGN}_phobert_selection.json",
        {
            "selected": selected,
            "validation_runs": [r["run_id"] for r in results],
            "test_used_for_selection": False,
        },
        immutable=True,
    )
    final = []
    for seed in [42, 123]:
        r = trial(
            {**selected, "epochs": 8, "seed": seed},
            selection_rows,
            selection_text,
            protocol,
            phase="final",
        )
        final.append(r)
        write(ROOT / f"experiments/evaluations/{CAMPAIGN}_phobert_results.json", final)
        print(
            json.dumps(
                {
                    "final": r["run_id"],
                    "test_pair_micro_f1": r["test_metrics"]["mentioned_micro_f1"],
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()

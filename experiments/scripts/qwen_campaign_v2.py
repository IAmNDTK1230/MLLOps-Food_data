"""Corrective weak-SQL campaign; v1 invalid evidence preserved, no production writes."""

import argparse
import gc
import json
import os

os.environ["CUDA_MODULE_LOADING"] = "LAZY"
import numpy as np
import torch

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    sha,
    write,
)
from experiments.scripts.common import RUNS as RUNS
from experiments.scripts.qwen_followup import load_model
from experiments.scripts.qwen_weak_campaign import cases, evaluate, pack, train_adapter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["train", "evaluate"])
    args = parser.parse_args()
    assert torch.cuda.is_available()
    free, total = torch.cuda.mem_get_info()
    assert free > 4.8 * 1024**3
    torch.cuda.set_per_process_memory_fraction(0.80 if args.stage == "train" else 0.70, 0)
    torch.set_num_threads(2)
    from peft import PeftModel
    from transformers import AutoTokenizer

    source = next(
        s
        for s in json.loads(
            (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
        )
        if s["model"].endswith("Instruct")
    )
    manifest = json.loads(
        (ROOT / "experiments/datasets/manifests/sql_weak_v2.json").read_text(encoding="utf-8")
    )
    assert all(v["independent_python_reference_guard_passed"] for v in manifest["splits"].values())
    tok = AutoTokenizer.from_pretrained(ROOT / source["snapshot"], local_files_only=True)
    tok.pad_token = tok.eos_token
    train = cases("train", "sql_weak_v2")
    dev = cases("validation", "sql_weak_v2")
    lengths = [len(pack(tok, r)[0]) for r in train + dev]
    limit = next(n for n in [256, 384, 512] if n >= max(lengths))
    protocol = {
        "dataset": "sql_weak_v2",
        "supervision": manifest["supervision"],
        "splits": manifest["splits"],
        "source_csv_sha256": manifest["source_csv_sha256"],
        "source_revision": source["revision"],
        "tokenizer_revision": source["revision"],
        "max_sequence_length": limit,
        "train_dev_token_p50": float(np.percentile(lengths, 50)),
        "train_dev_token_p95": float(np.percentile(lengths, 95)),
        "train_dev_token_max": max(lengths),
        "precision": "NF4 double-quant linear weights FP16 compute; FP32 non-quantized parameters via identical PEFT preparation in before/after",
        "CUDA_MODULE_LOADING": "LAZY",
        "source_quality_guard": "Independent CSV Python aggregates verified168references; case-insensitive status predicates and explicit schema vocabulary",
        "test_disclosure": manifest["test_disclosure"],
        "reference_scope": "Weak authored SQLite proxy, not independent human QA or production PostgreSQL",
        "production_modified": False,
    }
    write(
        ROOT / "experiments/datasets/manifests/qwen_token_protocol_v2.json",
        protocol,
        immutable=True,
    )
    training_file = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_training_v2.json"
    if args.stage == "train":
        if training_file.exists():
            print("Corrected v2 training already completed; no retraining", flush=True)
            return
        base = load_model(source)
        pilot = train[:64]
        results = []

        def config(lr=1e-4, rank=8, dropout=0.05, phase="pilot", epochs=1):
            return {
                "phase": phase,
                "rank": rank,
                "alpha": 2 * rank,
                "dropout": dropout,
                "learning_rate": lr,
                "micro_batch_size": 1,
                "gradient_accumulation": 8,
                "effective_batch_size": 8,
                "epochs": epochs,
                "seed": 42,
                "sequence_length": limit,
                "max_grad_norm": 1.0,
                "warmup_ratio": 0.1,
                "loss_mask": "assistant only",
            }

        for lr in [5e-5, 1e-4, 2e-4]:
            base, r = train_adapter(base, tok, pilot, dev, config(lr=lr), protocol, source, limit)
            results.append(r)
            print(
                json.dumps({"v2_pilot": r["run_id"], "dev_loss": r["best_validation_loss"]}),
                flush=True,
            )
        best = min(results, key=lambda r: r["best_validation_loss"])["config"]
        for rank in [16, 32]:
            try:
                base, r = train_adapter(
                    base,
                    tok,
                    pilot,
                    dev,
                    config(lr=best["learning_rate"], rank=rank),
                    protocol,
                    source,
                    limit,
                )
                results.append(r)
            except torch.cuda.OutOfMemoryError:
                print("Measured rank capacity failure; no blind retry", flush=True)
        best = min(results, key=lambda r: r["best_validation_loss"])["config"]
        base, r = train_adapter(
            base,
            tok,
            pilot,
            dev,
            config(lr=best["learning_rate"], rank=best["rank"], dropout=0),
            protocol,
            source,
            limit,
        )
        results.append(r)
        chosen = min(results, key=lambda r: r["best_validation_loss"])["config"]
        write(
            ROOT / f"experiments/manifests/{CAMPAIGN}_qwen_selection_v2.json",
            {
                "selected": chosen,
                "trial_ids": [r["run_id"] for r in results],
                "selection": "Corrected DEV target-token loss only; identical predeclared search; no TEST-driven adjustment",
                "v1_invalidated": True,
            },
            immutable=True,
        )
        base, final = train_adapter(
            base,
            tok,
            train,
            dev,
            {**chosen, "phase": "final", "epochs": 2},
            protocol,
            source,
            limit,
        )
        write(
            training_file,
            {
                "selected_adapter": final,
                "pilot_results": results,
                "protocol": protocol,
                "source": source,
            },
            immutable=True,
        )
        print(
            json.dumps(
                {
                    "v2_training": "COMPLETED",
                    "adapter": final["adapter"],
                    "adapter_sha256": final["adapter_sha256"],
                }
            ),
            flush=True,
        )
        return
    trained = json.loads(training_file.read_text(encoding="utf-8"))
    assert trained["protocol"] == protocol
    final = trained["selected_adapter"]
    assert sha(ROOT / final["adapter"] / "adapter_model.safetensors") == final["adapter_sha256"]
    base = load_model(source)
    test = cases("test", "sql_weak_v2")
    torch.cuda.reset_peak_memory_stats()
    before = evaluate(base, tok, test, "instruct_before_sql_v2", protocol, source["revision"])
    model = PeftModel.from_pretrained(base, ROOT / final["adapter"], is_trainable=False)
    gc.collect()
    torch.cuda.empty_cache()
    after = evaluate(
        model,
        tok,
        test,
        "instruct_after_sql_v2",
        protocol,
        source["revision"],
        adapter=final["adapter_sha256"],
    )
    result = {
        **trained,
        "before": before,
        "after": after,
        "control_precision": protocol["precision"],
        "resource_conditions": "Both fresh inference controls use lazy module loading, same preparation, allocator70%, per-case cleanup; no training optimizer in process",
        "v1_invalidated": True,
        "scope": "Corrective weak SQL re-evaluation with original memberships, not a pristine independent test",
    }
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json",
        result,
        immutable=True,
    )
    print(
        json.dumps(
            {
                "v2_pair": "COMPLETED",
                "before": before["execution_correct_over_all_eligible"],
                "after": after["execution_correct_over_all_eligible"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Second final seed, fixed selected hyperparameters; never choose a TEST winner."""

import argparse
import gc
import json
import os

os.environ["CUDA_MODULE_LOADING"] = "LAZY"
import torch

from experiments.scripts.common import CAMPAIGN, ROOT, sha, write
from experiments.scripts.qwen_followup import load_model
from experiments.scripts.qwen_weak_campaign import cases, evaluate, train_adapter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["train", "evaluate"])
    args = parser.parse_args()
    original = json.loads(
        (ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_training_v2.json").read_text(
            encoding="utf-8"
        )
    )
    protocol = original["protocol"]
    source = original["source"]
    target = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_seed123_training_v2.json"
    if args.stage == "train" and target.exists():
        print("Seed123 training complete; reused", flush=True)
        return
    assert torch.cuda.is_available()
    assert torch.cuda.mem_get_info()[0] > 4.8 * 1024**3
    torch.cuda.set_per_process_memory_fraction(0.80 if args.stage == "train" else 0.70, 0)
    torch.set_num_threads(2)
    from peft import PeftModel
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(ROOT / source["snapshot"], local_files_only=True)
    tok.pad_token = tok.eos_token
    model = load_model(source)
    if args.stage == "train":
        config = {**original["selected_adapter"]["config"], "seed": 123}
        model, result = train_adapter(
            model,
            tok,
            cases("train", "sql_weak_v2"),
            cases("validation", "sql_weak_v2"),
            config,
            protocol,
            source,
            protocol["max_sequence_length"],
        )
        write(
            target,
            {
                "selected_adapter": result,
                "protocol": protocol,
                "source": source,
                "seed": 123,
                "selection": "Same selected hyperparameters as seed42; no TEST-based choice",
            },
            immutable=True,
        )
        print(
            json.dumps(
                {"seed123_training": "COMPLETED", "adapter_sha256": result["adapter_sha256"]}
            ),
            flush=True,
        )
        return
    trained = json.loads(target.read_text(encoding="utf-8"))
    result = trained["selected_adapter"]
    assert sha(ROOT / result["adapter"] / "adapter_model.safetensors") == result["adapter_sha256"]
    model = PeftModel.from_pretrained(model, ROOT / result["adapter"], is_trainable=False)
    gc.collect()
    torch.cuda.empty_cache()
    measured = evaluate(
        model,
        tok,
        cases("test", "sql_weak_v2"),
        "instruct_after_sql_v2_seed123",
        protocol,
        source["revision"],
        adapter=result["adapter_sha256"],
    )
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_seed123_evaluation_v2.json",
        {
            "training": trained,
            "evaluation": measured,
            "primary_seed_for_RAG": 42,
            "no_best_test_seed_selection": True,
        },
        immutable=True,
    )
    print(
        json.dumps(
            {
                "seed123_evaluation": "COMPLETED",
                "execution_correct_rate": measured["execution_correct_over_all_eligible"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Fresh adapter-only evaluation with the exact completed prepared-model control.

Both use NF4/FP16 linear compute + FP32 non-quantized parameters from PEFT's
prepare_model_for_kbit_training. No optimizer or training run is recreated.
Incomplete fresh FP16-unquantized attempts are excluded from this comparison.
"""

import gc
import json
import os

os.environ["CUDA_MODULE_LOADING"] = "LAZY"
import torch

from experiments.scripts.common import CAMPAIGN, ROOT, RUNS, identity, sha, write
from experiments.scripts.qwen_weak_campaign import cases, evaluate


def main():
    assert not (ROOT / "experiments/manifests/sql_weak_v1_invalidation.json").exists(), (
        "V1 references invalid; use qwen_campaign_v2 evaluate"
    )
    diagnostic = json.loads(
        (ROOT / "experiments/manifests/cuda_small_layer_diagnostic.json").read_text(
            encoding="utf-8"
        )
    )
    assert diagnostic["stages"][-1]["free_bytes"] > 4.8 * 1024**3, (
        "Insufficient headroom AFTER kernel probe; no full model load"
    )
    free, total = torch.cuda.mem_get_info()
    assert free > 4.8 * 1024**3
    torch.cuda.set_per_process_memory_fraction(0.70, 0)
    torch.set_num_threads(2)
    from peft import PeftModel, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    legacy = next(
        p
        for p in RUNS.glob("qwen-before-after_*/final_manifest.json")
        if json.loads(p.read_text(encoding="utf-8"))["results"]["condition"]
        == "instruct_before_weak_sql"
    )
    before = json.loads(legacy.read_text(encoding="utf-8"))["results"]
    initial = json.loads((legacy.parent / "initial_manifest.json").read_text(encoding="utf-8"))
    protocol = initial["protocol"]
    finalpath = next(RUNS.glob("qwen-qlora-final_*/final_manifest.json"))
    final = json.loads(finalpath.read_text(encoding="utf-8"))["results"]
    assert sha(ROOT / final["adapter"] / "adapter_model.safetensors") == final["adapter_sha256"]
    selection = json.loads(
        (ROOT / f"experiments/manifests/{CAMPAIGN}_qwen_selection.json").read_text(encoding="utf-8")
    )
    pilots = [
        json.loads((RUNS / r / "final_manifest.json").read_text(encoding="utf-8"))["results"]
        for r in selection["trial_ids"]
    ]
    source = next(
        s
        for s in json.loads(
            (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
        )
        if s["model"].endswith("Instruct")
    )
    tok = AutoTokenizer.from_pretrained(ROOT / source["snapshot"], local_files_only=True)
    tok.pad_token = tok.eos_token
    test = cases("test")
    oldpred = json.loads(
        (ROOT / f"experiments/predictions/{CAMPAIGN}/{before['run_id']}.json").read_text(
            encoding="utf-8"
        )
    )
    assert [r["id"] for r in oldpred] == [r["id"] for r in test] and all(
        p["reference_sha256"] == identity(r["completion"])
        for p, r in zip(oldpred, test, strict=False)
    )
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    base = AutoModelForCausalLM.from_pretrained(
        ROOT / source["snapshot"],
        local_files_only=True,
        quantization_config=quant,
        dtype=torch.float16,
        device_map={"": 0},
        attn_implementation="sdpa",
    )
    base = prepare_model_for_kbit_training(
        base,
        use_gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
    )
    gc.collect()
    torch.cuda.empty_cache()
    model = PeftModel.from_pretrained(base, ROOT / final["adapter"], is_trainable=False)
    print(
        json.dumps(
            {
                "prepared_adapter_allocated_bytes": torch.cuda.memory_allocated(),
                "prepared_adapter_reserved_bytes": torch.cuda.memory_reserved(),
                "cuda_free_bytes": torch.cuda.mem_get_info()[0],
            }
        ),
        flush=True,
    )
    after = evaluate(
        model,
        tok,
        test,
        "instruct_after_weak_sql_fresh_prepared",
        protocol,
        source["revision"],
        adapter=final["adapter_sha256"],
    )
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after.json",
        {
            "before": before,
            "after": after,
            "selected_adapter": final,
            "pilot_results": pilots,
            "protocol": protocol,
            "control_precision": "BOTH NF4 double-quant FP16 compute + FP32 non-quantized parameters through identical prepare_model_for_kbit_training call",
            "resource_conditions": "Original before uses original allocation policy; after uses lazy CUDA module loading/per-case cache cleanup. Accuracy comparison is controlled; latency is not a clean paired resource experiment.",
            "excluded_incomplete_attempts": "FP16-unquantized control attempts were resource interrupted; none is used as a complete control.",
            "training_completed_but_combined_inference_failed": True,
        },
    )
    print(
        json.dumps(
            {
                "status": "COMPLETED_WEAK_SQL_PAIR",
                "before": before["execution_correct_over_all_eligible"],
                "after": after["execution_correct_over_all_eligible"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        write(
            ROOT / "experiments/evaluations/qwen_prepared_after_failure.json",
            {
                "status": "BLOCKED_OR_FAILED_EVALUATION",
                "training_checkpoint_preserved": True,
                "error_type": type(error).__name__,
                "message": str(error)[:250],
            },
        )
        raise

"""Fresh inference-only controlled evaluation after successful adapter training.

The combined training process exhausted CUDA memory during after-generation.
No retraining: discard optimizer/training allocations by ending that process.
Both paired conditions here use the SAME fresh FP16-unquantized / NF4-linear base.
The earlier prepare-for-training FP32-embedding baseline is not the causal control.
"""

import json

import torch

from experiments.scripts.common import CAMPAIGN, ROOT, RUNS, sha, write
from experiments.scripts.qwen_followup import load_model
from experiments.scripts.qwen_weak_campaign import cases, evaluate


def main():
    assert not (ROOT / "experiments/manifests/sql_weak_v1_invalidation.json").exists(), (
        "V1 references invalid; use qwen_campaign_v2 evaluate"
    )
    assert torch.cuda.is_available()
    free, total = torch.cuda.mem_get_info()
    assert free > 4.8 * 1024**3
    torch.cuda.set_per_process_memory_fraction(0.70, 0)
    torch.set_num_threads(2)
    from peft import PeftModel
    from transformers import AutoTokenizer

    selected = json.loads(
        (ROOT / f"experiments/manifests/{CAMPAIGN}_qwen_selection.json").read_text(encoding="utf-8")
    )
    finals = list(RUNS.glob("qwen-qlora-final_*/final_manifest.json"))
    assert len(finals) == 1
    final_manifest = json.loads(finals[0].read_text(encoding="utf-8"))
    final = final_manifest["results"]
    assert sha(ROOT / final["adapter"] / "adapter_model.safetensors") == final["adapter_sha256"]
    protocol = json.loads((finals[0].parent / "initial_manifest.json").read_text(encoding="utf-8"))[
        "protocol"
    ]
    protocol = {
        **protocol,
        "inference_condition": "Fresh inference-only process; NF4 double-quant linear weights with FP16 unquantized embeddings/head in BOTH before/after. No optimizer, training hooks, or prepare_model_for_kbit_training casts.",
        "resolved_failure": "Combined training process completed and saved adapter, but after-generation CUDA memory allocation failed. Training not repeated; original failure retained.",
        "paired_control": "New before result here; earlier prepared FP32-embedding before is excluded from paired attribution.",
    }
    if not (ROOT / "experiments/manifests/qwen_posttraining_failure_resolution.json").exists():
        write(
            ROOT / "experiments/manifests/qwen_posttraining_failure_resolution.json",
            {
                "training_completed": True,
                "training_run_id": final["run_id"],
                "failed_stage": "post-training generation, combined process",
                "original_failure": json.loads(
                    (ROOT / "experiments/evaluations/qwen_local_failure.json").read_text(
                        encoding="utf-8"
                    )
                ),
                "resolution": "Fresh inference-only process, same base precision for both paired conditions; no retraining",
                "resource_guard_free_bytes": free,
            },
            immutable=True,
        )
    sources = json.loads(
        (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
    )
    source = next(s for s in sources if s["model"].endswith("Instruct"))
    tok = AutoTokenizer.from_pretrained(ROOT / source["snapshot"], local_files_only=True)
    tok.pad_token = tok.eos_token
    base = load_model(source, prepared=False)
    print(
        json.dumps(
            {
                "after_loader_cleanup_allocated_bytes": torch.cuda.memory_allocated(),
                "after_loader_cleanup_reserved_bytes": torch.cuda.memory_reserved(),
                "cuda_free_bytes": torch.cuda.mem_get_info()[0],
            }
        ),
        flush=True,
    )
    torch.cuda.reset_peak_memory_stats()
    before = evaluate(
        base,
        tok,
        cases("test"),
        "instruct_before_inference_only_weak_sql",
        protocol,
        source["revision"],
    )
    model = PeftModel.from_pretrained(base, ROOT / final["adapter"], is_trainable=False)
    after = evaluate(
        model,
        tok,
        cases("test"),
        "instruct_after_inference_only_weak_sql",
        protocol,
        source["revision"],
        adapter=final["adapter_sha256"],
    )
    pilots = [
        json.loads((RUNS / run / "final_manifest.json").read_text(encoding="utf-8"))["results"]
        for run in selected["trial_ids"]
    ]
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after.json",
        {
            "before": before,
            "after": after,
            "selected_adapter": final,
            "pilot_results": pilots,
            "protocol": protocol,
            "training_completed_but_combined_inference_failed": True,
        },
    )
    print(
        json.dumps(
            {
                "status": "COMPLETED_WEAK_EXPERIMENT",
                "before_execution_rate": before["execution_correct_over_all_eligible"],
                "after_execution_rate": after["execution_correct_over_all_eligible"],
                "adapter": final["adapter"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Actual resource-gated QLoRA, explicitly WEAK SQL proxy, never production deployment."""

import gc
import json
import os
import random
import re
import sqlite3
import time

import numpy as np
import torch

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    finish,
    identity,
    metric,
    run_start,
    sha,
    write,
)


def cases(split, version="sql_weak_v1"):
    assert version in ["sql_weak_v1", "sql_weak_v2"]
    path = ROOT / f"experiments/datasets/private/{version}/{split}.jsonl"
    expected = json.loads(
        (ROOT / f"experiments/datasets/manifests/{version}.json").read_text(encoding="utf-8")
    )["splits"][split]
    assert sha(path) == expected["sha256"], "Frozen weak split hash mismatch"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == expected["n"]
    return rows


def pack(tok, row):
    prompt = tok.apply_chat_template(
        row["messages"], tokenize=True, return_dict=False, add_generation_prompt=True
    )
    target = tok(row["completion"] + tok.eos_token, add_special_tokens=False)["input_ids"]
    return prompt + target, [-100] * len(prompt) + target, len(prompt)


def validate_loss(model, tok, rows, limit):
    model.eval()
    total = 0.0
    tokens = 0
    with torch.no_grad():
        for row in rows:
            ids, labels, _ = pack(tok, row)
            assert len(ids) <= limit
            values = torch.tensor([ids], device="cuda")
            targets = torch.tensor([labels], device="cuda")
            out = model(
                input_ids=values,
                attention_mask=torch.ones_like(values),
                labels=targets,
                use_cache=False,
            )
            count = sum(v != -100 for v in labels)
            total += float(out.loss) * count
            tokens += count
    return total / tokens


def sql_score(text, reference):
    text = re.sub(r"^```(?:sql)?\s*|\s*```$", "", text.strip(), flags=re.I).strip()
    text = text.removesuffix(";")
    attempt = bool(re.match(r"^SELECT\b", text, re.I))
    safe = (
        attempt
        and not re.search(
            r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|PRAGMA|CREATE|REPLACE|load_extension)\b",
            text,
            re.I,
        )
        and ";" not in text
    )
    result = {
        "attempt": attempt,
        "safe": safe,
        "syntax_valid": False,
        "execution_correct": False,
        "sql_exact_match": " ".join(text.lower().split())
        == " ".join(reference["completion"].lower().removesuffix(";").split()),
    }
    if not safe:
        return result
    db = ROOT / "experiments/datasets/private/sql_weak_v1/canonical_snapshot.sqlite"
    with sqlite3.connect("file:" + str(db.resolve()) + "?mode=ro", uri=True) as c:
        c.execute("PRAGMA query_only=ON")
        deadline = time.monotonic() + 5
        c.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
        try:
            rows = c.execute(text).fetchall()
            result["syntax_valid"] = True

            def canonical(values):
                return sorted(
                    [
                        tuple(round(v, 2) if isinstance(v, float) else v for v in row)
                        for row in values
                    ],
                    key=repr,
                )

            result["execution_correct"] = canonical(rows) == canonical(
                reference["reference_rows"]
            ) and bool(re.search(r"\bfact_order\b", text, re.I))
        except sqlite3.Error:
            pass
    return result


def evaluate(
    model, tok, rows, name, protocol, base_revision, adapter=None, prompt_variant="schema"
):
    folder, done = run_start(
        "qwen-before-after",
        {
            "condition": name,
            "source_revision": base_revision,
            "adapter": adapter,
            "prompt_variant": prompt_variant,
            "quantization": "NF4 double-quant FP16 compute",
            "max_new_tokens": 96,
            "do_sample": False,
        },
        protocol,
    )
    if done:
        return json.loads((folder / "final_manifest.json").read_text(encoding="utf-8"))["results"]
    model.eval()
    model.config.use_cache = True
    partial = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.partial.json"
    predictions = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else []
    assert [p["id"] for p in predictions] == [r["id"] for r in rows[: len(predictions)]], (
        "Resume must preserve exact case order"
    )
    with torch.inference_mode():
        for row in rows[len(predictions) :]:
            prompt = tok.apply_chat_template(
                row["messages"],
                tokenize=True,
                return_dict=False,
                add_generation_prompt=True,
                return_tensors="pt",
            ).to("cuda")
            torch.cuda.synchronize()
            started = time.perf_counter()
            output = model.generate(
                input_ids=prompt,
                attention_mask=torch.ones_like(prompt),
                max_new_tokens=96,
                do_sample=False,
                pad_token_id=tok.eos_token_id,
                use_cache=True,
            )
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - started
            new = output[0, prompt.shape[1] :]
            text = tok.decode(new, skip_special_tokens=True)
            measured = sql_score(text, row)
            print(
                json.dumps(
                    {
                        "evaluation": name,
                        "completed_examples": len(predictions) + 1,
                        "total_examples": len(rows),
                    }
                ),
                flush=True,
            )
            predictions.append(
                {
                    "id": row["id"],
                    **measured,
                    "input_tokens": prompt.shape[1],
                    "output_tokens": len(new),
                    "latency_ms": elapsed * 1000,
                    "generated_sql": text,
                    "reference_sha256": identity(row["completion"]),
                }
            )
            write(partial, predictions)
            del output, prompt, new
            gc.collect()
            torch.cuda.empty_cache()
    n = len(rows)
    attempts = sum(r["attempt"] for r in predictions)
    correct = sum(r["execution_correct"] for r in predictions)
    result = {
        "condition": name,
        "n": n,
        "model_sql_attempt_coverage": attempts / n,
        "model_sql_success_conditional_on_attempt": correct / attempts if attempts else None,
        "execution_correct_over_all_eligible": correct / n,
        "sql_syntax_valid": sum(r["syntax_valid"] for r in predictions) / n,
        "sql_exact_match": sum(r["sql_exact_match"] for r in predictions) / n,
        "unsafe_query_rate": sum(not r["safe"] for r in predictions) / n,
        "latency_p50_ms": float(np.percentile([r["latency_ms"] for r in predictions], 50)),
        "latency_p95_ms": float(np.percentile([r["latency_ms"] for r in predictions], 95)),
        "mean_input_tokens": float(np.mean([r["input_tokens"] for r in predictions])),
        "mean_output_tokens": float(np.mean([r["output_tokens"] for r in predictions])),
        "gpu_peak_bytes": torch.cuda.max_memory_allocated(),
        "run_id": folder.name,
        "reference_engine": "SQLite experimental proxy; not production PostgreSQL",
        "functional_fallback_acceptance": "NOT_EVALUATED_NO_PRODUCTION_FALLBACK; raw model only",
        "supervision": "WEAK_SYNTHETIC_VERIFIED_SQL_NOT_HUMAN_QA",
    }
    path = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.json"
    write(path, predictions, immutable=True)
    metric(folder, {k: v for k, v in result.items() if isinstance(v, (int, float))})
    finish(folder, result, [path])
    model.config.use_cache = False
    return result


def train_adapter(base, tok, train_rows, dev, config, protocol, source, limit):
    from peft import (
        LoraConfig,
        get_peft_model,
        get_peft_model_state_dict,
        set_peft_model_state_dict,
    )
    from transformers import get_linear_schedule_with_warmup

    folder, done = run_start(
        "qwen-qlora-final" if config["phase"] == "final" else "qwen-qlora-sweep", config, protocol
    )
    if done:
        return base, json.loads((folder / "final_manifest.json").read_text(encoding="utf-8"))[
            "results"
        ]
    random.seed(config["seed"])
    np.random.seed(config["seed"])
    torch.manual_seed(config["seed"])
    torch.cuda.manual_seed_all(config["seed"])
    lora = LoraConfig(
        r=config["rank"],
        lora_alpha=config["alpha"],
        lora_dropout=config["dropout"],
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(base, lora)
    model.config.use_cache = False
    parameters = [p for p in model.parameters() if p.requires_grad]
    assert all("lora_" in name for name, p in model.named_parameters() if p.requires_grad)
    counts = model.get_nb_trainable_parameters()
    output = ROOT / "experiments/checkpoints" / CAMPAIGN / folder.name
    output.mkdir(parents=True, exist_ok=True)
    opt = torch.optim.AdamW(parameters, lr=config["learning_rate"])
    batches = len(train_rows)
    steps_per_epoch = (batches + config["gradient_accumulation"] - 1) // config[
        "gradient_accumulation"
    ]
    steps = steps_per_epoch * config["epochs"]
    scheduler = get_linear_schedule_with_warmup(opt, max(1, int(0.1 * steps)), steps)
    state = {
        "epoch": 0,
        "next_example": 0,
        "global_step": 0,
        "best_val": float("inf"),
        "bad_epochs": 0,
        "tokens_processed": 0,
    }
    resume = output / "resume.pt"
    if resume.exists():
        saved = torch.load(resume, map_location="cpu", weights_only=False)
        assert saved["config"] == config
        set_peft_model_state_dict(model, saved["adapter"])
        opt.load_state_dict(saved["optimizer"])
        scheduler.load_state_dict(saved["scheduler"])
        state = saved["state"]
        torch.set_rng_state(saved["torch_rng"])
        torch.cuda.set_rng_state_all(saved["cuda_rng"])
        del saved
    started = time.perf_counter()
    torch.cuda.reset_peak_memory_stats()
    history = []

    def save_state():
        tmp = resume.with_suffix(".tmp")
        torch.save(
            {
                "adapter": get_peft_model_state_dict(model),
                "optimizer": opt.state_dict(),
                "scheduler": scheduler.state_dict(),
                "state": state,
                "config": config,
                "torch_rng": torch.get_rng_state(),
                "cuda_rng": torch.cuda.get_rng_state_all(),
            },
            tmp,
        )
        os.replace(tmp, resume)

    def save_best():
        model.save_pretrained(output / "best", safe_serialization=True)
        p = output / "best/adapter_config.json"
        meta = json.loads(p.read_text(encoding="utf-8"))
        meta["base_model_name_or_path"] = source["model"]
        meta["revision"] = source["revision"]
        write(p, meta)

    try:
        for epoch in range(state["epoch"], config["epochs"]):
            order = np.random.default_rng(config["seed"] + epoch).permutation(batches)
            model.train()
            opt.zero_grad(set_to_none=True)
            loss_sum = 0.0
            seen = 0
            first = state["next_example"] if epoch == state["epoch"] else 0
            for offset in range(first, batches):
                row = train_rows[order[offset]]
                ids, labels, _ = pack(tok, row)
                assert len(ids) <= limit, "No silent target/prompt truncation permitted"
                values = torch.tensor([ids], device="cuda")
                targets = torch.tensor([labels], device="cuda")
                out = model(
                    input_ids=values,
                    attention_mask=torch.ones_like(values),
                    labels=targets,
                    use_cache=False,
                )
                loss = out.loss
                assert torch.isfinite(loss)
                (loss / config["gradient_accumulation"]).backward()
                loss_sum += float(loss)
                seen += 1
                state["tokens_processed"] += len(ids)
                if (offset + 1) % config["gradient_accumulation"] == 0 or offset + 1 == batches:
                    norm = torch.nn.utils.clip_grad_norm_(parameters, 1.0)
                    opt.step()
                    scheduler.step()
                    opt.zero_grad(set_to_none=True)
                    state.update(
                        epoch=epoch, next_example=offset + 1, global_step=state["global_step"] + 1
                    )
                    metric(
                        folder,
                        {
                            "training_loss": loss_sum / max(1, seen),
                            "gradient_norm": float(norm),
                            "learning_rate": scheduler.get_last_lr()[0],
                            "tokens_processed": state["tokens_processed"],
                            "tokens_per_second": state["tokens_processed"]
                            / max(0.01, time.perf_counter() - started),
                            "gpu_allocated_bytes": torch.cuda.memory_allocated(),
                            "gpu_peak_bytes": torch.cuda.max_memory_allocated(),
                        },
                        state["global_step"],
                    )
                    if state["global_step"] % 4 == 0:
                        save_state()
            val = validate_loss(model, tok, dev, limit)
            history.append(
                {
                    "epoch": epoch + 1,
                    "training_loss": loss_sum / max(1, seen),
                    "evaluation_loss": val,
                    "global_step": state["global_step"],
                }
            )
            metric(folder, history[-1], state["global_step"])
            if val < state["best_val"]:
                state.update(best_val=val, bad_epochs=0)
                save_best()
            else:
                state["bad_epochs"] += 1
            state.update(epoch=epoch + 1, next_example=0)
            save_state()
            if state["bad_epochs"] >= 2:
                break
        artifact = output / "best/adapter_model.safetensors"
        assert artifact.exists() and artifact.stat().st_size < 500 * 1024 * 1024
        result = {
            "config": config,
            "best_validation_loss": state["best_val"],
            "training_seconds": time.perf_counter() - started,
            "tokens_processed": state["tokens_processed"],
            "trainable_parameters": counts[0],
            "total_parameters": counts[1],
            "trainable_percent": 100 * counts[0] / counts[1],
            "peak_gpu_bytes": torch.cuda.max_memory_allocated(),
            "adapter": str((output / "best").relative_to(ROOT)),
            "adapter_sha256": sha(artifact),
            "adapter_bytes": artifact.stat().st_size,
            "history": history,
            "run_id": folder.name,
            "base_revision": source["revision"],
            "precision": "Frozen NF4 double-quant base, FP16 compute, trainable LoRA FP32",
            "loss_mask": "All system/user/prompt tokens=-100; assistant SQL + EOS supervised",
            "truncated_training_examples": 0,
            "weak_supervision": True,
        }
        finish(folder, result, [artifact])
        write(
            output / "adapter_manifest.json",
            {
                "results": result,
                "dataset_protocol": protocol,
                "model": source["model"],
                "revision": source["revision"],
            },
            immutable=True,
        )
        return model.unload(), result
    except Exception as error:
        write(
            folder / "failure.json",
            {
                "status": "FAILED",
                "error_type": type(error).__name__,
                "message": "Training failed; no deployment or claim of successful fine-tuning",
                "weak_supervision": True,
            },
        )
        try:
            base = model.unload()
        except Exception:
            pass
        raise
    finally:
        gc.collect()
        torch.cuda.empty_cache()


def main():
    assert not (ROOT / "experiments/manifests/sql_weak_v1_invalidation.json").exists(), (
        "V1 reference semantics invalid; use qwen_campaign_v2"
    )
    assert torch.cuda.is_available(), "QLoRA needs an authorized CUDA device"
    free, total = torch.cuda.mem_get_info()
    assert free > 4.8 * 1024**3, (
        "Insufficient free VRAM; use prepared private Colab workflow, never stop accepted services"
    )
    write(
        ROOT / "experiments/manifests/qwen_capacity_preflight.json",
        {
            "free_vram_bytes_after_cuda_context": free,
            "total_vram_bytes": total,
            "minimum_free_vram_gib": 4.8,
            "estimate": "NF4 linear weights ~1.4 GiB; unquantized FP32 embeddings/head ~1.2 GiB; rank8 parameters+grad+Adam ~0.4 GiB; checkpointed short-sequence activations/workspace budget ~1.3 GiB. Bounded rank8 first step; OOM stops and is recorded. No production services stopped.",
            "initial_guard_failure": "5.3 GiB guard excluded the CUDA runtime context; no weights were loaded in that attempt.",
        },
    )
    torch.cuda.set_per_process_memory_fraction(0.88, 0)
    torch.set_num_threads(2)
    from peft import PeftModel, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    sources = json.loads(
        (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
    )
    source = next(r for r in sources if r["model"].endswith("Instruct"))
    assert source["download_status"] == "COMPLETED"
    snapshot = ROOT / source["snapshot"]
    tok = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    tok.pad_token = tok.eos_token
    train = cases("train")
    dev = cases("validation")
    test = cases("test")
    sizes = [len(pack(tok, r)[0]) for r in train + dev]
    limit = next(n for n in [256, 384, 512] if n >= max(sizes))
    data_manifest = json.loads(
        (ROOT / "experiments/datasets/manifests/sql_weak_v1.json").read_text(encoding="utf-8")
    )
    protocol = {
        "dataset": data_manifest["dataset"],
        "supervision": data_manifest["supervision"],
        "splits": data_manifest["splits"],
        "source_csv_sha256": data_manifest["source_csv_sha256"],
        "source_revision": source["revision"],
        "tokenizer_revision": source["revision"],
        "inference_framework": "Transformers/PEFT NF4, same before/after; no GGUF versus FP16 causal comparison",
        "scope": "Weak SQL-only SQLite proxy; not human QA or production PostgreSQL",
        "max_sequence_length": limit,
        "train_token_p50": float(np.percentile(sizes, 50)),
        "train_token_p95": float(np.percentile(sizes, 95)),
        "train_token_max": max(sizes),
    }
    write(
        ROOT / "experiments/datasets/manifests/qwen_token_protocol.json", protocol, immutable=True
    )
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    base = AutoModelForCausalLM.from_pretrained(
        snapshot,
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
    before = evaluate(base, tok, test, "instruct_before_weak_sql", protocol, source["revision"])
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
            json.dumps({"pilot": r["run_id"], "validation_loss": r["best_validation_loss"]}),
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
            print(
                "Rank candidate exceeded measured capacity; failure saved, no blind retry",
                flush=True,
            )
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
        ROOT / f"experiments/manifests/{CAMPAIGN}_qwen_selection.json",
        {
            "selected": chosen,
            "trial_ids": [r["run_id"] for r in results],
            "selection": "Validation loss only; no final test tuning",
        },
        immutable=True,
    )
    base, final = train_adapter(
        base, tok, train, dev, {**chosen, "phase": "final", "epochs": 2}, protocol, source, limit
    )
    model = PeftModel.from_pretrained(base, ROOT / final["adapter"], is_trainable=False)
    after = evaluate(
        model,
        tok,
        test,
        "instruct_after_weak_sql",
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
            "pilot_results": results,
            "protocol": protocol,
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
    try:
        main()
    except Exception as error:
        write(
            ROOT / "experiments/evaluations/qwen_local_failure.json",
            {
                "status": "FAILED_OR_RESOURCE_BLOCKED",
                "error_type": type(error).__name__,
                "message": str(error)[:350],
                "production_modified": False,
                "training_success_claimed": False,
            },
        )
        raise

"""Same-framework base / prompt / RAG proxy evaluation, all separate from production."""

import gc
import json
import os
import re
import sqlite3
import time

os.environ["CUDA_MODULE_LOADING"] = "LAZY"
import numpy as np
import torch

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    data,
    finish,
    identity,
    metric,
    run_start,
    sha,
    write,
)
from experiments.scripts.qwen_weak_campaign import cases, evaluate


def load_model(source, prepared=True):
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        ROOT / source["snapshot"],
        local_files_only=True,
        quantization_config=quant,
        dtype=torch.float16,
        device_map={"": 0},
        attn_implementation="sdpa",
    )
    if prepared:
        from peft import prepare_model_for_kbit_training

        model = prepare_model_for_kbit_training(
            model,
            use_gradient_checkpointing=True,
            gradient_checkpointing_kwargs={"use_reentrant": False},
        )
    gc.collect()
    torch.cuda.empty_cache()
    return model


def rag_records():
    from experiments.scripts.retrieval_campaign import ASPECT_VI, POLARITY
    from src.foody.review_models.relevance import relevance_gate

    rows, _, _, _ = data()
    items = rows["test"]
    root = ROOT / "experiments/runtime/retrieval" / CAMPAIGN
    selection = json.loads(
        (ROOT / f"experiments/manifests/{CAMPAIGN}_retrieval_review_selection.json").read_text(
            encoding="utf-8"
        )
    )
    # Query embeddings are reproduced from their hash-addressed CPU vector cache.
    cache = sqlite3.connect(root / "embedding_cache.sqlite")
    dense = np.load(root / "test_review_dense.npz")
    vectors = dense["vectors"]
    docids = dense["document_ids"]
    index = sqlite3.connect(root / "test_review.sqlite")
    records = []
    for a in [4, 5, 11]:
        for polarity in [1, 2]:
            q = f"Đánh giá {POLARITY[polarity]} về {ASPECT_VI[a]}"
            v = np.frombuffer(
                cache.execute("SELECT vector FROM vectors WHERE id=?", (identity(q),)).fetchone()[
                    0
                ],
                dtype=np.float32,
            )
            scores = vectors @ v
            d = [int(docids[i]) for i in np.argsort(-scores, kind="stable")]
            expression = " OR ".join('"' + t + '"' for t in re.findall(r"\w+", q.lower()))
            b = [
                int(docids[i - 1])
                for i, _ in index.execute(
                    "SELECT rowid,bm25(chunks) FROM chunks WHERE chunks MATCH ? ORDER BY bm25(chunks),rowid",
                    (expression,),
                )
            ]
            rr = {}
            k = selection["rrf_k"]
            weight = selection["bm25_weight"]
            for ranked, w in [(b, weight), (d, 1 - weight)]:
                for rank, doc in enumerate(ranked):
                    rr[doc] = rr.get(doc, 0) + w / (k + rank + 1)
            h = sorted(rr, key=lambda doc: (-rr[doc], doc))
            gold = {i for i, row in enumerate(items) if row["labels"][a] == polarity}

            def context(ranking, gate=False):
                # Only COMPLETE short reviews; never certify a label using a truncated snippet.
                valid = [i for i in ranking if len(items[i]["text"]) <= 400]
                if gate:
                    valid = [
                        i
                        for i in valid
                        if relevance_gate(items[i]["text"])["relevance_label"] == "RELEVANT"
                    ]
                return valid[:4]

            contexts = {
                "direct": [],
                "bm25": context(b),
                "dense": context(d),
                "hybrid": context(h),
                "hybrid_gate": context(h, True),
            }
            records.append(
                {
                    "id": f"a{a}_p{polarity}",
                    "question": q,
                    "gold": sorted(gold),
                    "contexts": contexts,
                    "source": items,
                }
            )
    cache.close()
    index.close()
    return records, selection


def rag_evaluate(model, tok, condition, records, protocol, adapter=None):
    mode = {
        "finetuned_direct": "direct",
        "hybrid_validator": "hybrid_gate",
        "finetuned_hybrid_validator": "hybrid_gate",
    }.get(condition, condition)
    validator = "validator" in condition
    folder, done = run_start(
        "rag-ablation",
        {
            "condition": condition,
            "adapter_sha256": adapter,
            "max_new_tokens": 80,
            "do_sample": False,
            "max_complete_reviews": 4,
            "max_review_characters": 400,
            "gate": "accepted weak proxy + domain routing if gated",
            "validator": "citation membership + strict JSON policy; never inspect gold labels"
            if validator
            else None,
        },
        protocol,
    )
    if done:
        return json.loads((folder / "final_manifest.json").read_text(encoding="utf-8"))["results"]
    partial = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.partial.json"
    predictions = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else []
    assert [p["id"] for p in predictions] == [r["id"] for r in records[: len(predictions)]]
    model.eval()
    model.config.use_cache = True
    with torch.inference_mode():
        for row in records[len(predictions) :]:
            docs = row["contexts"][mode]
            lookup = {f"R{i + 1}": doc for i, doc in enumerate(docs)}
            context = (
                "\n".join(f"[{ref}] {row['source'][doc]['text']}" for ref, doc in lookup.items())
                or "(không có bằng chứng)"
            )
            messages = [
                {
                    "role": "system",
                    "content": 'Chỉ dựa vào đánh giá được cung cấp. Không dùng kiến thức bên ngoài. Trả JSON duy nhất: {"verdict":"SUPPORTED" hoặc "INSUFFICIENT","citations":["R1"]}. SUPPORTED khi có đánh giá nêu đúng khía cạnh và cảm xúc của câu hỏi; nếu không có thì INSUFFICIENT và citations rỗng.',
                },
                {"role": "user", "content": row["question"] + "\nĐánh giá:\n" + context},
            ]
            inputs = tok.apply_chat_template(
                messages,
                tokenize=True,
                return_dict=False,
                add_generation_prompt=True,
                return_tensors="pt",
            ).to("cuda")
            torch.cuda.synchronize()
            start = time.perf_counter()
            out = model.generate(
                input_ids=inputs,
                attention_mask=torch.ones_like(inputs),
                do_sample=False,
                max_new_tokens=80,
                pad_token_id=tok.eos_token_id,
            )
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - start
            text = tok.decode(out[0, inputs.shape[1] :], skip_special_tokens=True)
            raw_valid = False
            raw_supported = False
            refs = []
            try:
                parsed = json.loads(
                    re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
                )
                refs = parsed.get("citations", [])
                raw_supported = parsed.get("verdict") == "SUPPORTED"
                raw_valid = (
                    isinstance(refs, list)
                    and parsed.get("verdict") in ["SUPPORTED", "INSUFFICIENT"]
                    and all(isinstance(r, str) and r in lookup for r in refs)
                    and (bool(refs) if raw_supported else not refs)
                )
            except (ValueError, AttributeError, TypeError):
                pass
            supported = raw_supported and (raw_valid if validator else True)
            safe_refs = (
                [r for r in refs if isinstance(r, str) and r in lookup]
                if isinstance(refs, list)
                else []
            )
            gold = set(row["gold"])
            correct_citations = sum(lookup[r] in gold for r in safe_refs)
            available = any(doc in gold for doc in docs)
            predictions.append(
                {
                    "id": row["id"],
                    "generated_output": text,
                    "raw_json_and_citation_policy_valid": raw_valid,
                    "raw_supported": raw_supported,
                    "delivered_supported": supported,
                    "validator_abstained": bool(validator and not raw_valid),
                    "context_has_human_aspect_polarity_gold": available,
                    "cited_review_gold_aligned": correct_citations,
                    "cited_reviews_in_context": len(safe_refs),
                    "citation_gold_proxy_success": bool(
                        supported and safe_refs and correct_citations == len(safe_refs)
                    ),
                    "context_document_ids": docs,
                    "context_content_hashes": [identity(row["source"][i]["text"]) for i in docs],
                    "latency_ms": elapsed * 1000,
                    "input_tokens": inputs.shape[1],
                    "output_tokens": out.shape[1] - inputs.shape[1],
                }
            )
            write(partial, predictions)
            del out, inputs
            gc.collect()
            torch.cuda.empty_cache()
    n = len(predictions)
    delivered = sum(p["delivered_supported"] for p in predictions)
    citations = sum(p["cited_reviews_in_context"] for p in predictions)
    result = {
        "condition": condition,
        "n": n,
        "run_id": folder.name,
        "raw_policy_valid_rate": sum(p["raw_json_and_citation_policy_valid"] for p in predictions)
        / n,
        "supported_answer_coverage": delivered / n,
        "abstention_rate": 1 - delivered / n,
        "context_gold_available_rate": sum(
            p["context_has_human_aspect_polarity_gold"] for p in predictions
        )
        / n,
        "citation_gold_alignment_conditional": sum(
            p["cited_review_gold_aligned"] for p in predictions
        )
        / citations
        if citations
        else None,
        "citation_gold_proxy_success_over_all": sum(
            p["citation_gold_proxy_success"] for p in predictions
        )
        / n,
        "latency_p50_ms": float(np.median([p["latency_ms"] for p in predictions])),
        "semantic_answer_accuracy": "NOT_MEASURED: structured verdict only, no independent human QA",
        "hallucination_rate": "NOT_MEASURED: review-level aspect labels do not certify free-form factual claims",
        "scope": "6 predeclared derived VLSP TEST queries; complete short-review context subset; weak restaurant gate, no human spam accuracy",
    }
    path = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.json"
    write(path, predictions, immutable=True)
    metric(folder, {k: v for k, v in result.items() if isinstance(v, (int, float))})
    finish(folder, result, [path])
    print(
        json.dumps({"rag_condition": condition, "coverage": result["supported_answer_coverage"]}),
        flush=True,
    )
    return result


def main():
    assert torch.cuda.is_available()
    free, total = torch.cuda.mem_get_info()
    assert free > 4.8 * 1024**3
    torch.cuda.set_per_process_memory_fraction(0.70, 0)
    torch.set_num_threads(2)
    from peft import PeftModel
    from transformers import AutoTokenizer

    sources = json.loads(
        (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
    )
    instruct = next(s for s in sources if s["model"].endswith("Instruct"))
    base_source = next(s for s in sources if not s["model"].endswith("Instruct"))
    completed = json.loads(
        (ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json").read_text(
            encoding="utf-8"
        )
    )
    protocol = completed["protocol"]
    version = protocol["dataset"]
    test = cases("test", version)
    tok = AutoTokenizer.from_pretrained(ROOT / instruct["snapshot"], local_files_only=True)
    tok.pad_token = tok.eos_token
    base_protocol = {
        **protocol,
        "source_revision": base_source["revision"],
        "tokenizer_revision": instruct["revision"],
        "precision": "NF4 FP16 compute; FP32 non-quantized parameters, prepared=True",
        "comparison_caveat": "Common Instruct chat format; base is not chat-trained; not the causal QLoRA control",
    }
    base = load_model(base_source)
    pretrained = evaluate(
        base, tok, test, "qwen_pretrained_same_chat_prompt", base_protocol, base_source["revision"]
    )
    del base
    gc.collect()
    torch.cuda.empty_cache()
    model = load_model(instruct)
    examples = cases("train", version)[:3]
    fewshot = []
    for row in test:
        messages = [row["messages"][0]]
        for example in examples:
            messages.extend(
                [example["messages"][-1], {"role": "assistant", "content": example["completion"]}]
            )
        messages.append(row["messages"][-1])
        fewshot.append({**row, "messages": messages})
    few_protocol = {
        **protocol,
        "fewshot_train_ids": [r["id"] for r in examples],
        "fewshot_rule": "First3 training examples predeclared; no validation/test answers or execution results in prompts",
    }
    prompt_before = evaluate(
        model,
        tok,
        fewshot,
        "instruct_fewshot_before",
        few_protocol,
        instruct["revision"],
        prompt_variant="schema_plus_3_train_examples",
    )
    records, selection = rag_records()
    rp = {
        "dataset": "VLSP2018 TEST500 closed pool",
        "query_ids": [r["id"] for r in records],
        "qrels": "human aspect/polarity derived, not independently judged question gold",
        "rrf_selection": selection,
        "embedding_condition": "review; same accepted MiniLM hash from retrieval campaign",
        "embedding_sha256": "634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99",
        "same_evidence_before_after": True,
        "model_revision": instruct["revision"],
        "quantization": "NF4 FP16 compute with FP32 non-quantized parameters; prepared=True in both controls",
        "CUDA_MODULE_LOADING": "LAZY",
        "gate_sha256": sha(ROOT / "models/phobert_absa/relevance.joblib"),
        "source_sha256": sha(
            ROOT / "experiments/runtime/retrieval" / CAMPAIGN / "test_review_citations.json"
        ),
    }
    rag = []
    for condition in ["direct", "bm25", "dense", "hybrid", "hybrid_gate", "hybrid_validator"]:
        rag.append(rag_evaluate(model, tok, condition, records, rp))
    adapter = completed["selected_adapter"]
    model = PeftModel.from_pretrained(model, ROOT / adapter["adapter"], is_trainable=False)
    prompt_after = evaluate(
        model,
        tok,
        fewshot,
        "instruct_fewshot_after",
        few_protocol,
        instruct["revision"],
        adapter=adapter["adapter_sha256"],
        prompt_variant="schema_plus_3_train_examples",
    )
    rag.append(
        rag_evaluate(
            model, tok, "finetuned_hybrid_validator", records, rp, adapter["adapter_sha256"]
        )
    )
    rag.append(rag_evaluate(model, tok, "finetuned_direct", records, rp, adapter["adapter_sha256"]))
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_followup_v2.json",
        {
            "pretrained": pretrained,
            "fewshot_before": prompt_before,
            "fewshot_after": prompt_after,
            "rag": rag,
            "rag_protocol": rp,
        },
    )


if __name__ == "__main__":
    main()

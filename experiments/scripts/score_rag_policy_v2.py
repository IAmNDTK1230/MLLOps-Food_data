"""Independent structured-policy scoring; no oracle correction and no generation.

Gold labels are used only by the scorer. The validator sees JSON/citation IDs,
never labels. Invalid raw citations cannot receive partial success credit.
"""

import json
import re

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    finish,
    identity,
    metric,
    run_start,
    sha,
    write,
)
from experiments.scripts.common import RUNS as RUNS
from src.experiments.absa.data import load


def main():
    source = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_followup_v2.json"
    follow = json.loads(source.read_text(encoding="utf-8"))
    dataset, _ = load()
    items = dataset["test"]
    out = []
    for condition in follow["rag"]:
        generation = condition["run_id"]
        pred = ROOT / f"experiments/predictions/{CAMPAIGN}/{generation}.json"
        rows = json.loads(pred.read_text(encoding="utf-8"))
        validator = "validator" in condition["condition"]
        scored = []
        for row in rows:
            m = re.fullmatch(r"a(\d+)_p(\d+)", row["id"])
            assert m
            a, p = map(int, m.groups())
            docs = row["context_document_ids"]
            assert len(docs) == len(row["context_content_hashes"]) and all(
                identity(items[i]["text"]) == digest
                for i, digest in zip(docs, row["context_content_hashes"], strict=False)
            )
            lookup = {f"R{i + 1}": doc for i, doc in enumerate(docs)}
            available = any(items[i]["labels"][a] == p for i in docs)
            assert available == row["context_has_human_aspect_polarity_gold"]
            parsed = None
            valid = False
            refs = []
            supported = False
            try:
                parsed = json.loads(
                    re.sub(
                        r"^```(?:json)?\s*|\s*```$", "", row["generated_output"].strip(), flags=re.I
                    )
                )
                refs = parsed.get("citations", [])
                supported = parsed.get("verdict") == "SUPPORTED"
                valid = (
                    isinstance(refs, list)
                    and parsed.get("verdict") in ["SUPPORTED", "INSUFFICIENT"]
                    and all(isinstance(ref, str) and ref in lookup for ref in refs)
                    and (bool(refs) if supported else not refs)
                )
            except (ValueError, AttributeError, TypeError):
                pass
            delivered = (
                parsed
                if valid
                else {"verdict": "INSUFFICIENT", "citations": []}
                if validator
                else None
            )
            delivered_supported = supported and (valid if validator else True)
            # Membership and complete-reference validity are required; never drop bad IDs
            # and then credit the remaining good IDs as a fully correct citation list.
            citation_success = bool(
                valid
                and supported
                and refs
                and all(items[lookup[ref]]["labels"][a] == p for ref in refs)
            )
            delivered_valid = valid or validator
            decision_correct = bool(delivered_valid and delivered_supported == available)
            overall_success = bool(
                citation_success if available else delivered_valid and not delivered_supported
            )
            scored.append(
                {
                    "id": row["id"],
                    "raw_policy_valid": valid,
                    "raw_supported_assertion": supported,
                    "delivered_supported": delivered_supported,
                    "validated_payload": delivered,
                    "context_gold_available": available,
                    "citation_gold_proxy_success": citation_success,
                    "raw_unsupported_supported_assertion_proxy": bool(
                        supported and not citation_success
                    ),
                    "delivered_unsupported_supported_assertion_proxy": bool(
                        delivered_supported and not citation_success
                    ),
                    "decision_correct_proxy": decision_correct,
                    "overall_policy_task_success_proxy": overall_success,
                    "validator_fallback": bool(validator and not valid),
                    "valid_supported_payload": bool(valid and supported),
                    "explicit_insufficient_payload": bool(
                        (valid or validator) and not delivered_supported
                    ),
                    "invalid_delivered_response": bool(not validator and not valid),
                }
            )
        n = len(scored)
        no_gold = [r for r in scored if not r["context_gold_available"]]
        result = {
            "condition": condition["condition"],
            "n": n,
            "source_generation_run_id": generation,
            "raw_policy_valid_rate": sum(r["raw_policy_valid"] for r in scored) / n,
            "supported_answer_coverage": sum(r["delivered_supported"] for r in scored) / n,
            "abstention_rate": 1 - sum(r["delivered_supported"] for r in scored) / n,
            "citation_gold_proxy_success_over_all": sum(
                r["citation_gold_proxy_success"] for r in scored
            )
            / n,
            "raw_unsupported_assertion_proxy_rate": sum(
                r["raw_unsupported_supported_assertion_proxy"] for r in scored
            )
            / n,
            "delivered_unsupported_assertion_proxy_rate": sum(
                r["delivered_unsupported_supported_assertion_proxy"] for r in scored
            )
            / n,
            "insufficient_context_cases": len(no_gold),
            "insufficient_evidence_correctness_proxy": sum(
                r["decision_correct_proxy"] for r in no_gold
            )
            / len(no_gold)
            if no_gold
            else None,
            "overall_policy_task_success_proxy": sum(
                r["overall_policy_task_success_proxy"] for r in scored
            )
            / n,
            "valid_supported_answer_coverage": sum(r["valid_supported_payload"] for r in scored)
            / n,
            "explicit_insufficient_response_rate": sum(
                r["explicit_insufficient_payload"] for r in scored
            )
            / n,
            "invalid_delivered_response_rate": sum(r["invalid_delivered_response"] for r in scored)
            / n,
            "raw_supported_assertion_rate": sum(r["raw_supported_assertion"] for r in scored) / n,
            "legacy_not_supported_claim_rate": 1
            - sum(r["delivered_supported"] for r in scored) / n,
            "scope": "Legacy abstention_rate=1-supported claims includes invalid outputs; use explicit_insufficient_response_rate and invalid_delivered_response_rate separately. Six human-aspect-derived queries; review-level relevance proxy and deterministic JSON/citation policy only. Not independent human QA or free-form hallucination/Vietnamese quality.",
            "latency_p50_ms": condition["latency_p50_ms"],
        }
        folder, done = run_start(
            "rag-policy-evaluation",
            {
                "source_generation_run_id": generation,
                "validator": validator,
                "scoring_protocol": "All cited IDs must be valid; no gold-based correction; deterministic rejection payload",
            },
            {
                "dataset": "VLSP2018 TEST500 /6derived queries",
                "source_prediction_sha256": sha(pred),
                "scorer_sha256": sha(__file__),
            },
        )
        result["run_id"] = folder.name
        if not done:
            artifact = ROOT / f"experiments/evaluations/{folder.name}.json"
            write(artifact, {"metrics": result, "cases": scored}, immutable=True)
            metric(folder, {k: v for k, v in result.items() if isinstance(v, (int, float))})
            finish(folder, result, [artifact])
        out.append(result)
    write(
        ROOT / f"experiments/evaluations/{CAMPAIGN}_rag_policy_scored_v2.json", out, immutable=True
    )
    print(
        json.dumps(
            {
                "conditions_scored": len(out),
                "generation_repeated": False,
                "gold_used_by_validator": False,
            }
        )
    )


if __name__ == "__main__":
    main()

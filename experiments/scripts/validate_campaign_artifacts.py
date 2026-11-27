"""One final integrity/consistency pass; no model load, retraining or database write."""

import json
import math
import re

from experiments.scripts.common import CAMPAIGN, ROOT, RUNS, sha, write


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    checks = []
    failures = []

    def check(label, condition, details):
        (checks if condition else failures).append(
            {"check": label, "status": "PASS" if condition else "FAIL", "details": details}
        )

    baseline = load(ROOT / f"experiments/evaluations/{CAMPAIGN}_baseline_results.json")
    phi = load(ROOT / f"experiments/evaluations/{CAMPAIGN}_phobert_results.json")
    reference = None
    for row in baseline + phi:
        name = row["kind"] + "_seed" + str(row["seed"]) if "kind" in row else row["run_id"]
        p = ROOT / f"experiments/predictions/{CAMPAIGN}/{name}.json"
        pred = load(p)
        ids = pred["row_ids"]
        gold = pred["gold"]
        values = pred["predictions"]
        check(
            "ABSA frozen500membership " + name,
            ids == [f"test:{i}" for i in range(500)]
            and len(gold) == len(values) == 500
            and all(
                len(g) == len(v) == 12 and all(x in range(4) for x in g + v)
                for g, v in zip(gold, values, strict=False)
            ),
            str(p.relative_to(ROOT)),
        )
        if reference is None:
            reference = gold
        check(
            "ABSA same gold " + name, gold == reference, "Same500x12 labels across all8final runs"
        )
        tp = sum(
            g == v and g > 0
            for gr, vr in zip(gold, values, strict=False)
            for g, v in zip(gr, vr, strict=False)
        )
        fp = sum(
            v > 0 and g != v
            for gr, vr in zip(gold, values, strict=False)
            for g, v in zip(gr, vr, strict=False)
        )
        fn = sum(
            g > 0 and g != v
            for gr, vr in zip(gold, values, strict=False)
            for g, v in zip(gr, vr, strict=False)
        )
        computed = 2 * tp / (2 * tp + fp + fn)
        reported = row.get("test_metrics", row)["mentioned_micro_f1"]
        check(
            "ABSA prediction/report agreement " + name,
            math.isclose(computed, reported, abs_tol=1e-12),
            "Pair micro-F1 from numeric ledgers",
        )
    hash_count = 0
    for final in sorted(RUNS.glob("*/final_manifest.json")):
        data = load(final)
        for name, expected in data["artifacts"].items():
            p = (ROOT / name).resolve()
            assert ROOT.resolve() in p.parents
            check("ArtifactSHA " + name, p.is_file() and sha(p) == expected, final.parent.name)
            hash_count += 1
    source_manifest = load(ROOT / "experiments/manifests/qwen_upstream_sources.json")
    for item in source_manifest:
        for weight in item["expected_weight_files"]:
            p = ROOT / item["snapshot"] / weight["file"]
            check(
                "Official HF shard " + item["model"] + "/" + weight["file"],
                p.stat().st_size == weight["bytes"] and sha(p) == weight["sha256"],
                "Pinned source revision " + item["revision"],
            )
    v2 = load(ROOT / "experiments/datasets/manifests/sql_weak_v2.json")
    v1 = load(ROOT / "experiments/datasets/manifests/sql_weak_v1.json")
    for split in ["train", "validation", "test"]:
        a = load_jsonl(ROOT / v1["splits"][split]["file"])
        b = load_jsonl(ROOT / v2["splits"][split]["file"])
        check(
            "V2 preserves " + split + "memberships",
            [r["id"] for r in a] == [r["id"] for r in b]
            and sha(ROOT / v2["splits"][split]["file"]) == v2["splits"][split]["sha256"],
            "Reference/schema correction, no resplit",
        )
    check(
        "Shared SQLite unchanged",
        sha(ROOT / v2["sqlite_snapshot_reused"]) == v2["sqlite_snapshot_sha256"],
        "Read-only experimental snapshot reused",
    )
    check(
        "Canonical CSV unchanged",
        sha(ROOT / "data/cloud_export/orders_canonical.csv") == v2["source_csv_sha256"],
        "No canonical writes/reimport",
    )
    pair = load(ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json")
    follow = load(ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_followup_v2.json")
    rep = load(ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_seed123_evaluation_v2.json")
    test = load_jsonl(ROOT / v2["splits"]["test"]["file"])
    for item in [
        pair["before"],
        pair["after"],
        rep["evaluation"],
        follow["pretrained"],
        follow["fewshot_before"],
        follow["fewshot_after"],
    ]:
        pred = load(ROOT / f"experiments/predictions/{CAMPAIGN}/{item['run_id']}.json")
        check(
            "SQL24 membership " + item["condition"],
            [r["id"] for r in pred] == [r["id"] for r in test],
            "No incomplete prefixes counted",
        )
        check(
            "SQL numerator " + item["condition"],
            math.isclose(
                sum(r["execution_correct"] for r in pred) / 24,
                item["execution_correct_over_all_eligible"],
                abs_tol=1e-12,
            ),
            "Actual result flags and denominator24",
        )
    check(
        "Eight RAG conditions actually executed",
        len(follow["rag"]) == 8,
        "Includes direct fine-tuned condition, same6derived queries",
    )
    for item in follow["rag"]:
        p = ROOT / f"experiments/predictions/{CAMPAIGN}/{item['run_id']}.json"
        pred = load(p)
        check(
            "RAG6 membership " + item["condition"],
            [r["id"] for r in pred] == ["a4_p1", "a4_p2", "a5_p1", "a5_p2", "a11_p1", "a11_p2"],
            "Derived closed-pool judgments, not human QA",
        )
    check(
        "21retrieval conditions actually executed",
        len(load(ROOT / f"experiments/evaluations/{CAMPAIGN}_retrieval_results.json")) == 21,
        "7schemes x3engines",
    )
    figures = load(ROOT / "experiments/reports/figure_manifest.json")
    for figure in figures:
        check(
            "Figure artifacts " + figure["figure"],
            all(
                (ROOT / name).is_file() and (ROOT / name).stat().st_size > 0
                for name in figure["files"]
            ),
            "PNG + SVG",
        )
        for run in figure["run_ids"]:
            p = RUNS / run / "initial_manifest.json"
            if p.exists():
                check(
                    "No invalid V1 SQL figure source " + figure["figure"],
                    load(p)["protocol"].get("dataset") != "sql_weak_v1",
                    run,
                )
    text = (ROOT / "reports/defense/DEFENSE_QA_100_QUESTIONS_VI.md").read_text(encoding="utf-8")
    check(
        "Exactly100defense QAs",
        len(re.findall(r"^## \d+\.", text, re.M)) == 100,
        "Meta-defense material, not QA benchmark gold",
    )
    artifact = ROOT / "experiments/manifests/final_research_artifact_validation.json"
    write(
        artifact,
        {
            "status": "PASS" if not failures else "FAIL",
            "pass_checks": len(checks),
            "fail_checks": len(failures),
            "hashed_run_artifacts": hash_count,
            "checks": checks,
            "failures": failures,
            "scope": "Integrity/consistency only. Does not certify human QA quality, clean-machine startup, Colab execution or live/cloud services.",
        },
    )
    print(
        json.dumps(
            {
                "status": "PASS" if not failures else "FAIL",
                "pass_checks": len(checks),
                "fail_checks": len(failures),
                "hashed_run_artifacts": hash_count,
                "figure_pairs": len(figures),
            }
        )
    )
    assert not failures, "See validation receipt for exact failing checks"


def load_jsonl(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    main()

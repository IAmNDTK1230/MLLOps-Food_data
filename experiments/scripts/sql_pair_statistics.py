"""Negative weak-SQL result, paired cohorts and explicit template dependence."""

import collections
import json
import random
import statistics

from experiments.scripts.common import CAMPAIGN, ROOT, finish, metric, run_start, sha, write


def main():
    path = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json"
    pair = json.loads(path.read_text(encoding="utf-8"))
    cases = [
        json.loads(s)
        for s in (ROOT / "experiments/datasets/private/sql_weak_v2/test.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    preds = {}
    for label in ["before", "after"]:
        p = ROOT / f"experiments/predictions/{CAMPAIGN}/{pair[label]['run_id']}.json"
        rows = json.loads(p.read_text(encoding="utf-8"))
        assert [r["id"] for r in rows] == [r["id"] for r in cases]
        preds[label] = rows
    differences = [
        int(a["execution_correct"]) - int(b["execution_correct"])
        for a, b in zip(preds["after"], preds["before"], strict=False)
    ]
    intervals = []
    groups = {}
    for axis in ["restaurant_id", "scenario"]:
        grouped = collections.defaultdict(list)
        for case, difference in zip(cases, differences, strict=False):
            grouped[case[axis]].append(difference)
        means = [statistics.mean(v) for v in grouped.values()]
        rng = random.Random(20261124)
        boot = sorted(statistics.mean(rng.choices(means, k=len(means))) for _ in range(5000))
        intervals.append(
            {
                "cluster_axis": axis,
                "clusters": len(means),
                "mean_delta_execution_after_minus_before": statistics.mean(differences),
                "ci95_low": boot[124],
                "ci95_high": boot[4874],
                "bootstrap_repetitions": 5000,
                "warning": "Only2realized scenario families; entity and template correlations remain. Descriptive weak-proxy uncertainty, no human QA/general SQL significance claim.",
            }
        )
        groups[axis] = {
            k: {"n": len(v), "mean_delta": statistics.mean(v)} for k, v in grouped.items()
        }
    categories = {}
    for label, rows in preds.items():
        categories[label] = dict(
            collections.Counter(
                "correct"
                if p["execution_correct"]
                else "non_select_output"
                if not p["attempt"]
                else "rejected_attempted_sql"
                if not p["safe"]
                else "execution_invalid"
                if not p["syntax_valid"]
                else "executable_wrong_result"
                for p in rows
            )
        )
    results = {
        "n_questions": len(cases),
        "before_execution_correct": sum(p["execution_correct"] for p in preds["before"]),
        "after_execution_correct": sum(p["execution_correct"] for p in preds["after"]),
        "delta_execution_after_minus_before": statistics.mean(differences),
        "cluster_intervals": intervals,
        "cohorts": groups,
        "error_categories": categories,
        "conclusion": "Corrective v2 weak SQL result only; inspect measured paired delta. No TEST tuning, deployment or broad human-QA claim.",
        "task_scope": "Weak synthetic verified SQLite SQL only, not human QA or production PostgreSQL",
        "precision": pair.get("control_precision"),
    }
    target = ROOT / f"experiments/evaluations/{CAMPAIGN}_sql_pair_statistics_v2.json"
    write(target, results, immutable=True)
    folder, done = run_start(
        "text-to-sql",
        {
            "analysis": "Paired frozen-test SQL execution; restaurant and scenario cluster bootstrap",
            "seed": 20261124,
            "bootstrap": 5000,
        },
        {
            "pair_result_sha256": sha(path),
            "dataset": "sql_weak_v2",
            "test_cases": 24,
            "supervision": "weak SQL, not human QA",
        },
    )
    if not done:
        metric(folder, {k: v for k, v in results.items() if isinstance(v, (int, float))})
        finish(folder, results, [target])
    print(
        json.dumps(
            {
                "counts": [results["before_execution_correct"], results["after_execution_correct"]],
                "n": len(cases),
                "cluster_intervals": intervals,
                "error_categories": categories,
            }
        )
    )


if __name__ == "__main__":
    main()

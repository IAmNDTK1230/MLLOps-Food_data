"""Predeclared review-condition cluster intervals, not best-TEST scheme selection."""

import json
import random
import statistics

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    finish,
    metric,
    run_start,
    write,
)
from experiments.scripts.common import sha as sha


def main():
    results = json.loads(
        (ROOT / f"experiments/evaluations/{CAMPAIGN}_retrieval_results.json").read_text(
            encoding="utf-8"
        )
    )
    records = {}
    for mode in ["bm25", "dense", "hybrid"]:
        row = next(r for r in results if r["scheme"] == "review" and r["mode"] == mode)
        path = ROOT / f"experiments/predictions/{CAMPAIGN}/{row['run_id']}.json"
        records[mode] = json.loads(path.read_text(encoding="utf-8"))
    outcomes = []
    for other in ["bm25", "dense"]:
        a = {r["query_id"]: r for r in records["hybrid"]}
        b = {r["query_id"]: r for r in records[other]}
        assert a.keys() == b.keys()
        groups = {}
        for key, row in a.items():
            groups.setdefault(row["aspect"], []).append(row["ndcg_at_10"] - b[key]["ndcg_at_10"])
        cluster = [statistics.mean(v) for v in groups.values()]
        rng = random.Random(20261124)
        bootstrap = sorted(
            statistics.mean(rng.choices(cluster, k=len(cluster))) for _ in range(5000)
        )
        outcomes.append(
            {
                "condition": "review",
                "comparison": "hybrid minus " + other,
                "metric": "nDCG@10",
                "query_count": len(a),
                "aspect_clusters": len(cluster),
                "mean_difference": statistics.mean(cluster),
                "ci95_low": bootstrap[124],
                "ci95_high": bootstrap[4874],
                "bootstrap_repetitions": 5000,
                "scope": "12 aspect clusters; three polarity templates correlated within aspect; derived judgments, not human question-gold generalization",
                "selection": "Review scheme predeclared for statistical comparison; no choosing highest TEST scheme",
            }
        )
    path = ROOT / f"experiments/evaluations/{CAMPAIGN}_retrieval_cluster_intervals.json"
    write(path, outcomes, immutable=True)
    folder, done = run_start(
        "retrieval-statistics",
        {"bootstrap": 5000, "seed": 20261124, "predeclared_scheme": "review"},
        {"judgments": "VLSP aspect/polarity-derived closed pool", "clusters": 12, "queries": 36},
    )
    if not done:
        metric(folder, {"paired_cluster_comparisons": 2})
        finish(folder, {"comparisons": outcomes}, [path])
    print(json.dumps(outcomes))


if __name__ == "__main__":
    main()

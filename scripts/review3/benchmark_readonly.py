"""Existing BM25/qrels only; no model loads, telemetry, index creation or writes."""

import csv
import hashlib
import json
import math
import sqlite3
import statistics
from contextlib import closing
from pathlib import Path
from time import perf_counter

from src.rag_v2.lexical import match_expression


def run():
    source = Path("reports/rag/review_2025_2026_known_relevance.json")
    db = Path("data/foody/lexical_index_review_2025_2026/reviews.sqlite")
    cases = json.loads(source.read_text("utf-8"))["cases"]
    samples, found = [], []
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        for case in cases:
            expression = match_expression(case["query"])
            def search(expression=expression, restaurant_id=str(case["restaurant_id"])):
                return conn.execute("""SELECT r.review_id FROM reviews_fts f JOIN reviews r
                    ON r.review_id=f.review_id WHERE reviews_fts MATCH ? AND r.restaurant_id=?
                    ORDER BY bm25(reviews_fts) LIMIT 5""", (expression, restaurant_id)).fetchall()
            search()  # Declared warm-up, excluded from measurements.
            ids = set()
            for _ in range(3):
                start = perf_counter()
                ids = {r[0] for r in search()}
                samples.append((perf_counter() - start) * 1000)
            found.append(len(ids & set(case["known_relevant_review_ids"])) / len(case["known_relevant_review_ids"]))
    ordered = sorted(samples)
    result = {"evidence_id": "R3-BM25", "status": "MEASURED_HOST_SQLITE_ONLY", "n": len(samples),
              "mean_ms": statistics.mean(samples), "median_ms": statistics.median(samples),
              "p95_ms": ordered[max(0, math.ceil(.95 * len(ordered)) - 1)],
              "known_positive_recall_at_5": statistics.mean(found), "cases": len(cases),
              "warmup_per_case": 1, "repeats_per_case": 3,
              "qrels_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "limitation": "Sparse known-positive judgments; unjudged hits are not negatives. Not a baseline-vs-optimized or generation benchmark."}
    target = Path("docs/review3/INFERENCE_BENCHMARK.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as f:
        columns = ["evidence_id", "status", "n", "mean_ms", "median_ms", "p95_ms", "known_positive_recall_at_5", "cases", "limitation"]
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerow(result)
        writer.writerow({"evidence_id": "R3-QWEN", "status": "NOT_MEASURED_NO_CONTROLLED_BASELINE", "limitation": "No controlled before/after model latency, TTFT, tokens/s, VRAM or quality comparison executed"})
    print(json.dumps(result))
    return result


if __name__ == "__main__":
    run()

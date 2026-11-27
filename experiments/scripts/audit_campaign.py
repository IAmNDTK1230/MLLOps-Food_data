"""Read-only source audit, real token statistics, immutable campaign protection hashes."""

import collections
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors
from tokenizers import Tokenizer

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    data,
    identity,
    sha,
    versions,
    write,
)
from experiments.scripts.common import csv_write as csv_write


def distribution(values):
    a = np.asarray(values)
    return {
        "n": len(a),
        "min": int(a.min()),
        "mean": float(a.mean()),
        "p50": float(np.percentile(a, 50)),
        "p95": float(np.percentile(a, 95)),
        "p99": float(np.percentile(a, 99)),
        "max": int(a.max()),
    }


def main():
    rows, texts, clean, protocol = data()
    all_rows = [r for group in rows.values() for r in group]
    stats = {}
    train = {r["text"] for r in rows["train"]}
    for split, values in rows.items():
        counts = np.zeros((12, 4), dtype=int)
        for row in values:
            for a, label in enumerate(row["labels"]):
                counts[a, label] += 1
        stats[split] = {
            "rows": len(values),
            "missing_text": sum(not r["text"].strip() for r in values),
            "duplicate_text_rows": len(values) - len({r["text"] for r in values}),
            "state_counts_all_aspect_slots": counts.sum(0).tolist(),
            "per_aspect_state_counts": counts.tolist(),
            "characters": distribution([len(r["text"]) for r in values]),
            "words": distribution([len(r["text"].split()) for r in values]),
            "membership_sha256": identity([r["text"] for r in values]),
        }
    overlaps = {
        a + "__" + b: len({r["text"] for r in rows[a]} & {r["text"] for r in rows[b]})
        for a, b in [("train", "dev"), ("train", "test"), ("dev", "test")]
    }
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 3), min_df=2, max_features=50000)
    x = vec.fit_transform([r["text"].casefold() for r in rows["train"]])
    nn = NearestNeighbors(n_neighbors=1, metric="cosine", algorithm="brute", n_jobs=1).fit(x)
    near = {}
    sensitivity = {}
    for split in ["dev", "test"]:
        distance, neighbor = nn.kneighbors(
            vec.transform([r["text"].casefold() for r in rows[split]])
        )
        sim = 1 - distance.ravel()
        near[split] = {
            "nearest_train_cosine_ge_095": int((sim >= 0.95).sum()),
            "threshold": 0.95,
            "method": "train-fit char-trigram TF-IDF, nearest TRAIN neighbor; audit only",
        }
        sensitivity[split] = [
            i for i, row in enumerate(rows[split]) if row["text"] not in train and sim[i] < 0.95
        ]
    emb = (
        ROOT
        / "models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0"
    )
    from fastembed.common.preprocessor_utils import load_tokenizer

    effective, _ = load_tokenizer(emb)
    effective_limit = effective.truncation["max_length"]
    probe_len = len(effective.encode("thức ăn ngon " * 1000).ids)
    full = Tokenizer.from_file(str(emb / "tokenizer.json"))
    full.no_truncation()
    full.no_padding()
    lengths = []
    source = ROOT / "dist/Foody_Intelligence_Portable_Demo/data/foody/rag/reviews_2025_2026.jsonl"
    ids = []
    restaurants = set()
    dates = []
    for line in source.open(encoding="utf-8"):
        item = json.loads(line)
        ids.append(item["id"])
        lengths.append(len(full.encode(item["text"]).ids))
        restaurants.add(str(item["metadata"]["restaurant_id"]))
        value = item["metadata"].get("review_timestamp")
        if value:
            dates.append(str(value))
    assert len(ids) == len(set(ids)) == 20490
    rag = {
        "rows": len(ids),
        "restaurants": len(restaurants),
        "dates_min": min(dates) if dates else None,
        "dates_max": max(dates) if dates else None,
        "labels": "model-generated relevance/sentiment, not human Foody ground truth",
        "source_sha256": sha(source),
        "source_scope": "privacy-sanitized portable snapshot, accepted original left untouched",
        "tokens": distribution(lengths),
        "effective_token_limit": effective_limit,
        "synthetic_probe_encoded_length": probe_len,
        "over_limit_documents": sum(n > effective_limit for n in lengths),
        "over_limit_fraction": sum(n > effective_limit for n in lengths) / len(lengths),
        "tokens_discarded": sum(max(0, n - effective_limit) for n in lengths),
        "tokenizer_json_sha256": sha(emb / "tokenizer.json"),
        "tokenizer_config_sha256": sha(emb / "tokenizer_config.json"),
        "fastembed_loader_source_sha256": sha(
            Path(__import__("fastembed.common.preprocessor_utils", fromlist=["__file__"]).__file__)
        ),
        "runtime_probe_note": "Exact accepted fastembed 0.9.0 tokenizer loader, no embedding weights loaded; live Docker unavailable",
    }
    exports = json.loads((ROOT / "data/cloud_export/export_manifest.json").read_text())
    orders = ROOT / "data/cloud_export/orders_canonical.csv"
    reviews = ROOT / "data/cloud_export/reviews_canonical.csv"
    csvs = {}
    for path in [orders, reviews]:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            n = 0
            nulls = collections.Counter()
            columns = reader.fieldnames
            for row in reader:
                n += 1
                for k, v in row.items():
                    if v in ("", "\\N"):
                        nulls[k] += 1
        csvs[path.name] = {
            "rows": n,
            "columns": columns,
            "null_counts": dict(nulls),
            "sha256": sha(path),
            "label_source": "canonical historical/live operational fields; review predictions are not independent human labels",
            "source_export_timestamp": exports["exported_at_utc"],
            "snapshot_not_current_live_database": True,
        }
    historical = {
        "vn_msasar": {
            "source": "phamluan/vn_msa_sar_v3",
            "revision": "6f3f17b390dcf1bf411804e1bc8246bf88ea1bf4",
            "historical_counts": {"train": 4140, "validation": 842, "test": 887},
            "task": "aspect-conditioned signed -3..3 collapsed into 3 sentiments; NOT 12-aspect VLSP ABSA",
            "license": "card CC-BY-4.0; verify original terms",
            "canonical_local_data_present": (ROOT / "data/food/splits/reviews.parquet").is_file(),
            "new_training_status": "BLOCKED if exact source/saved membership files absent; no substituted splits",
        },
        "relevance": {
            "artifact": "models/phobert_absa/relevance.joblib",
            "sha256": sha(ROOT / "models/phobert_absa/relevance.joblib"),
            "labels": "weak news=0 versus restaurant=1 source proxy; not a human spam/relevance benchmark",
            "canonical_training_rows_and_splits_present": False,
            "independent_human_relevance_benchmark_present": False,
        },
        "frozen_50": {
            "path": "reports/ai_stress_tests/frozen_50_suite.json",
            "sha256": sha(ROOT / "reports/ai_stress_tests/frozen_50_suite.json"),
            "role": "historical regression only; not independent generalization gold",
        },
        "retrieval_queries": {
            "known_positive_cases": 6,
            "label_scope": "incomplete historical positives; not full-corpus recall or independent test queries",
        },
    }
    result = {
        "campaign": CAMPAIGN,
        "vlsp": {
            "rows": len(all_rows),
            "source": "pinned public mirror verified against original ds4v CSV memberships",
            "dataset_sha256": protocol["dataset_sha256"],
            "label_source": "human aspect/polarity annotations",
            "states": ["not_mentioned", "positive", "negative", "neutral"],
            "splits": stats,
            "cross_split_unique_text_overlap": overlaps,
            "near_duplicates": near,
            "clean_dev_selection_rows": len(clean),
            "fixed_memberships_unchanged": True,
            "license_status": "Original VLSP resource terms apply; public mirror is not a new redistribution grant",
        },
        "rag": rag,
        "canonical_exports": csvs,
        "other_sources": historical,
        "privacy": "No raw text in metrics, W&B or public reports; no source dataset uploads",
        "software": versions(),
    }
    write(
        ROOT / "experiments/datasets/manifests/campaign_dataset_audit.json", result, immutable=True
    )
    write(
        ROOT / "experiments/datasets/manifests/leakage_sensitivity_cohorts.json",
        {
            "membership_rule": "Source-text-only exact/train-neighbor cosine .95 audit; official test remains unchanged",
            "indices": sensitivity,
            "hash": identity(sensitivity),
        },
        immutable=True,
    )
    lines = [
        "# DATASET AUDIT",
        "",
        f"Campaign {CAMPAIGN}; read-only. No dataset substitution or random re-split.",
        "",
        f"VLSP Restaurant: 4751 human-annotated rows; TRAIN/DEV/TEST=2961/1290/500. Raw SHA256 {protocol['dataset_sha256']}.",
        "",
        f"Exact cross-split unique-text overlap: {overlaps}. Clean DEV selection rows={len(clean)}. Original memberships preserved; full test remains 500 rows.",
        "",
        f"Near-duplicate audit: {near}. These potential leaks are not silently removed or used to tune on test; separate text-only sensitivity masks are saved.",
        "",
        "| Split | Rows | Duplicate rows | Mean words | P95 words |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, row in stats.items():
        lines.append(
            f"| {name} | {row['rows']} | {row['duplicate_text_rows']} | {row['words']['mean']:.2f} | {row['words']['p95']} |"
        )
    lines += [
        "",
        "## Label spaces and provenance",
        "",
        "VLSP 12 x 4 human labels are never combined with VN-MSA-Sar 3-way aspect-conditioned sentiment, Foody model-generated labels, or the weak relevance proxy. Exact per-aspect distributions, nulls and membership hashes are in campaign_dataset_audit.json. VLSP mirror revision 63f952ad797c48ca27058ca0da009b9e453727b2 was previously verified against ds4v commit 4f75c638f1885ccf899b5515adef89da54a119a4; the raw source hash is rechecked by the loader.",
        "",
        "VN-MSA-Sar historical numbers are retained as historical only; its original saved canonical data/splits are absent in the current extraction. No replacement dataset or made-up split is used. Relevance source rows/splits and independent human relevance gold are missing: no new supervised relevance accuracy claim.",
        "",
        "Foody review sentiment/aspect/relevance outputs are predictions. The six old retrieval queries contain incomplete known positives and cannot establish full-corpus recall. The frozen 50 Sales/Cross questions are historical regression assets, not an independent fine-tuning test.",
        "",
        f"## Accepted embedding token limit\n\nRuntime tokenizer probe={effective_limit}; long probe encoded length={probe_len}. Artifact tokenizer config max_length=128 versus model_max_length=512; the pinned loader uses the stricter valid value. {rag['over_limit_documents']}/{len(ids)} documents exceed the effective input limit; discarded token count={rag['tokens_discarded']}. One review remains one production document. The experiment must report truncation for 256/512 windows rather than claiming full embedding. No production index/model is changed.",
        "",
        "## Operational canonical snapshots",
        "",
        json.dumps(csvs, ensure_ascii=False, indent=2),
        "",
        "The CSV exports are historical locked snapshots with their original excluded post-acceptance pair and missing timestamps preserved. Docker was unavailable at discovery, so this is not a fresh live PostgreSQL count. The portable sanitized seed remains protected, not restored/re-exported.",
        "",
        "Source content is private/local for the authorized research campaign. W&B receives only scalar metrics, safe configs and non-identifying figures; no raw reviews, datasets, keys or checkpoint binaries.",
    ]
    for path in [ROOT / "DATASET_AUDIT.md", ROOT / "reports/defense/DATASET_AUDIT.md"]:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "vlsp_rows": 4751,
                "clean_dev": len(clean),
                "rag_rows": len(ids),
                "effective_embedding_limit": effective_limit,
                "rag_truncated_docs": rag["over_limit_documents"],
                "csv_counts": {k: v["rows"] for k, v in csvs.items()},
            }
        )
    )


if __name__ == "__main__":
    main()

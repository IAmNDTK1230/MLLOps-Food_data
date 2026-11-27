"""Isolated closed-pool retrieval; aspect-derived judgments, never Foody recall gold."""

import json
import math
import sqlite3
import time

import numpy as np
from tokenizers import Tokenizer

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    csv_write,
    data,
    finish,
    identity,
    metric,
    run_start,
    sha,
    write,
)

SCHEMES = [
    ("review", 0, 0),
    ("128_0", 128, 0),
    ("128_32", 128, 32),
    ("256_0", 256, 0),
    ("256_32", 256, 32),
    ("512_0", 512, 0),
    ("512_64", 512, 64),
]
POLARITY = {1: "tích cực", 2: "tiêu cực", 3: "trung lập"}
ASPECT_VI = [
    "không gian",
    "giá đồ uống",
    "chất lượng đồ uống",
    "lựa chọn đồ uống",
    "giá món ăn",
    "chất lượng món ăn",
    "lựa chọn món ăn",
    "vị trí",
    "nhà hàng nói chung",
    "các vấn đề khác của nhà hàng",
    "giá nhà hàng",
    "dịch vụ",
]


def main():
    from fastembed import TextEmbedding

    rows, _, clean, protocol = data()
    emb = (
        ROOT
        / "models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0"
    )
    protected = {p.name: sha(p) for p in emb.rglob("*") if p.is_file()}
    full = Tokenizer.from_file(str(emb / "tokenizer.json"))
    full.no_truncation()
    full.no_padding()
    runtime = ROOT / "experiments/runtime/retrieval" / CAMPAIGN
    runtime.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(
        model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        specific_model_path=str(emb),
        local_files_only=True,
        threads=2,
        providers=["CPUExecutionProvider"],
    )
    cache = sqlite3.connect(runtime / "embedding_cache.sqlite")
    cache.execute("CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, vector BLOB NOT NULL)")

    def embed(texts):
        ids = [identity(t) for t in texts]
        found = {}
        missing = {}
        for key, text in zip(ids, texts, strict=False):
            row = cache.execute("SELECT vector FROM vectors WHERE id=?", (key,)).fetchone()
            if row:
                found[key] = np.frombuffer(row[0], dtype=np.float32)
            else:
                missing[key] = text
        for key, value in zip(
            missing, model.embed(list(missing.values()), batch_size=8), strict=False
        ):
            v = np.asarray(value, dtype=np.float32)
            v /= max(np.linalg.norm(v), 1e-12)
            found[key] = v
            cache.execute("INSERT OR IGNORE INTO vectors VALUES (?,?)", (key, v.tobytes()))
        cache.commit()
        return np.stack([found[k] for k in ids])

    questions = [
        {
            "id": f"a{a}_p{p}",
            "aspect": a,
            "polarity": p,
            "text": f"Đánh giá {polarity} về {ASPECT_VI[a]}",
        }
        for a in range(12)
        for p, polarity in POLARITY.items()
    ]
    qvectors = embed([q["text"] for q in questions])
    all_scores = []
    _details = []
    protocol = {
        **protocol,
        "benchmark": "VLSP closed pool; 36 fixed Vietnamese templates, aspect/polarity human-label-derived qrels; NOT independently judged retrieval questions",
        "embedding_sha256": sha(emb / "model_optimized.onnx"),
        "effective_input_limit": 128,
        "retrieval_engine": "SQLite FTS5 unicode61 BM25, exact normalized dense cosine; not production Chroma/HNSW latency",
        "split_rule": "DEV corpus and TEST corpus disjoint official memberships; tune RRF on clean DEV only",
        "query_templates_predeclared": questions,
        "schemes": SCHEMES,
    }

    def scores_for(split, source, scheme):
        name, window, overlap = scheme
        chunks = []
        docids = []
        citations = []
        lengths = []
        for i, row in source:
            text = row["text"]
            encoding = full.encode(text)
            offsets = encoding.offsets[1:-1]
            spans = [(0, len(text))] if not window else []
            if window:
                for start in range(0, len(offsets), window - overlap):
                    end = min(len(offsets), start + window)
                    if end <= start:
                        break
                    spans.append((offsets[start][0], offsets[end - 1][1]))
                    if end == len(offsets):
                        break
            for start, end in spans:
                part = text[start:end]
                chunks.append(part)
                docids.append(i)
                lengths.append(len(full.encode(part).ids))
                citations.append(
                    {
                        "chunk_id": len(chunks) - 1,
                        "document_id": i,
                        "start_char": start,
                        "end_char": end,
                        "content_sha256": identity(part),
                    }
                )
        started = time.perf_counter()
        vectors = embed(chunks)
        elapsed = time.perf_counter() - started
        index = sqlite3.connect(runtime / f"{split}_{name}.sqlite")
        index.execute(
            'CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(text, tokenize="unicode61 remove_diacritics 2")'
        )
        count = index.execute("SELECT count(*) FROM chunks").fetchone()[0]
        if count == 0:
            index.executemany("INSERT INTO chunks(text) VALUES (?)", [(t,) for t in chunks])
            index.commit()
        assert index.execute("SELECT count(*) FROM chunks").fetchone()[0] == len(chunks)
        np.savez_compressed(
            runtime / f"{split}_{name}_dense.npz", vectors=vectors, document_ids=docids
        )
        write(runtime / f"{split}_{name}_citations.json", citations)
        out = []
        for qi, q in enumerate(questions):
            gold = {i for i, r in source if r["labels"][q["aspect"]] == q["polarity"]}
            if not gold:
                continue
            dense_start = time.perf_counter()
            cs = vectors @ qvectors[qi]
            ds = {}
            for doc, score in zip(docids, cs, strict=False):
                ds[doc] = max(ds.get(doc, -2), float(score))
            dense = sorted(ds, key=lambda k: (-ds[k], k))
            dense_ms = (time.perf_counter() - dense_start) * 1000
            terms = full.encode(q["text"]).tokens
            import re

            terms = re.findall(r"\w+", q["text"].lower())
            expression = " OR ".join('"' + t + '"' for t in terms)
            bm_start = time.perf_counter()
            hits = index.execute(
                "SELECT rowid,bm25(chunks) FROM chunks WHERE chunks MATCH ? ORDER BY bm25(chunks),rowid",
                (expression,),
            ).fetchall()
            bm = []
            seen = set()
            for chunk, _score in hits:
                doc = docids[chunk - 1]
                if doc not in seen:
                    bm.append(doc)
                    seen.add(doc)
            bm_ms = (time.perf_counter() - bm_start) * 1000
            out.append(
                {
                    "query_id": q["id"],
                    "aspect": q["aspect"],
                    "gold": sorted(gold),
                    "bm25": bm,
                    "dense": dense,
                    "bm25_ms": bm_ms,
                    "dense_ms": dense_ms,
                }
            )
        index.close()
        return out, {
            "chunks": len(chunks),
            "documents": len(source),
            "vector_bytes": vectors.nbytes,
            "index_bytes": (runtime / f"{split}_{name}.sqlite").stat().st_size,
            "embedding_or_cache_seconds": elapsed,
            "over_limit_chunks": sum(n > 128 for n in lengths),
            "discarded_encoder_tokens": sum(max(0, n - 128) for n in lengths),
            "mean_chunk_tokens": float(np.mean(lengths)),
            "citation_mapping_sha256": sha(runtime / f"{split}_{name}_citations.json"),
        }

    def ranking(row, mode, k=60, weight=0.5):
        if mode != "hybrid":
            return row[mode]
        rank = {}
        for key, w in [("bm25", weight), ("dense", 1 - weight)]:
            for r, doc in enumerate(row[key]):
                rank[doc] = rank.get(doc, 0) + w / (k + r + 1)
        return sorted(rank, key=lambda doc: (-rank[doc], doc))

    def measure(records, mode, k=60, weight=0.5):
        values = []
        for row in records:
            ranked = ranking(row, mode, k, weight)
            gold = set(row["gold"])
            v = {"query_id": row["query_id"], "aspect": row["aspect"], "gold_count": len(gold)}
            for cutoff in [1, 5, 10]:
                relevant = sum(d in gold for d in ranked[:cutoff])
                v[f"recall_at_{cutoff}"] = relevant / len(gold)
                v[f"hit_at_{cutoff}"] = float(relevant > 0)
            v["mrr"] = next((1 / (i + 1) for i, d in enumerate(ranked) if d in gold), 0.0)
            ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(gold))))
            v["ndcg_at_10"] = (
                sum((d in gold) / math.log2(i + 2) for i, d in enumerate(ranked[:10])) / ideal
            )
            values.append(v)
        return {
            key: float(np.mean([r[key] for r in values]))
            for key in values[0]
            if key not in ["query_id", "aspect"]
        }, values

    dev_source = [(i, rows["dev"][i]) for i in clean]
    test_source = list(enumerate(rows["test"]))
    for scheme in SCHEMES:
        dev, resources = scores_for("dev", dev_source, scheme)
        grid = [
            (k, w, measure(dev, "hybrid", k, w)[0]["ndcg_at_10"])
            for k in [10, 60, 100]
            for w in [0.5, 0.7]
        ]
        k, weight, _ = max(grid, key=lambda x: x[2])
        selection = {
            "scheme": scheme,
            "rrf_k": k,
            "bm25_weight": weight,
            "validation_candidates": grid,
            "selection": "Clean DEV nDCG@10 only; TEST never selects a setting",
        }
        write(
            ROOT / f"experiments/manifests/{CAMPAIGN}_retrieval_{scheme[0]}_selection.json",
            selection,
            immutable=True,
        )
        test, resources = scores_for("test", test_source, scheme)
        for mode in ["bm25", "dense", "hybrid"]:
            folder, done = run_start(
                "retrieval-chunking",
                {"scheme": scheme, "mode": mode, "rrf_k": k, "bm25_weight": weight},
                protocol,
            )
            if done:
                result = json.loads((folder / "final_manifest.json").read_text(encoding="utf-8"))[
                    "results"
                ]
            else:
                means, values = measure(test, mode, k, weight)
                result = {
                    "scheme": scheme[0],
                    "mode": mode,
                    "n_queries": len(values),
                    "test_documents": len(test_source),
                    **means,
                    **resources,
                    "run_id": folder.name,
                    "scope": "Human aspect-derived closed-pool proxy, not full-corpus Foody retrieval accuracy",
                }
                pred = ROOT / f"experiments/predictions/{CAMPAIGN}/{folder.name}.json"
                write(pred, values, immutable=True)
                metric(folder, means)
                finish(folder, result, [pred, runtime / f"test_{scheme[0]}_citations.json"])
            all_scores.append(result)
        print(
            json.dumps(
                {
                    "scheme": scheme[0],
                    "completed_conditions": len(all_scores),
                    "test_chunks": resources["chunks"],
                }
            ),
            flush=True,
        )
        write(ROOT / f"experiments/evaluations/{CAMPAIGN}_retrieval_results.json", all_scores)
    csv_write(ROOT / "experiments/reports/tables/retrieval_chunking.csv", all_scores)
    assert protected == {p.name: sha(p) for p in emb.rglob("*") if p.is_file()}, (
        "Protected embedding artifacts changed"
    )
    cache.close()


if __name__ == "__main__":
    main()

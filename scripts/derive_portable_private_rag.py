"""Explicit copied-index maintenance: withhold contact documents; reuse vectors.

No model inference, training or accepted-index modification. Run only on the
dedicated copied release /app/data mount. Source store is retained until the
new store is independently checked and the maintenance container exits.
"""

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import chromadb
from chromadb.config import Settings


def main():
    assert os.getenv("FOODY_PORTABLE_MAINTENANCE") == "1"
    data = Path("/app/data/foody")
    source = data / "rag/reviews_2025_2026.jsonl"
    docs = [json.loads(x) for x in source.read_text(encoding="utf-8").splitlines()]
    removed = {
        r["id"] for r in docs if "[PHONE_REDACTED]" in r["text"] or "[EMAIL_REDACTED]" in r["text"]
    }
    kept = {r["id"]: r for r in docs if r["id"] not in removed}
    assert removed and kept
    old_path = data / "vector_store_review_2025_2026"
    new_path = data / "vector_store_portable_privacy"
    assert not new_path.exists()
    meta = json.loads((old_path / "index_manifest.json").read_text())
    settings = Settings(anonymized_telemetry=False)
    old = chromadb.PersistentClient(path=str(old_path), settings=settings).get_collection(
        meta["collection"]
    )
    new_client = chromadb.PersistentClient(path=str(new_path), settings=settings)
    new = new_client.create_collection(
        meta["collection"],
        configuration={"hnsw": {"space": "cosine", "num_threads": 1, "sync_threshold": 1000}},
    )
    added = 0
    proof = None
    for offset in range(0, old.count(), 256):
        batch = old.get(limit=256, offset=offset, include=["documents", "metadatas", "embeddings"])
        positions = [n for n, rid in enumerate(batch["ids"]) if rid in kept]
        if not positions:
            continue
        ids = [batch["ids"][n] for n in positions]
        texts = [batch["documents"][n] for n in positions]
        vectors = [batch["embeddings"][n].tolist() for n in positions]
        assert all(kept[rid]["text"] == text for rid, text in zip(ids, texts, strict=False))
        new.add(
            ids=ids,
            documents=texts,
            metadatas=[batch["metadatas"][n] for n in positions],
            embeddings=vectors,
        )
        added += len(ids)
        if proof is None:
            proof = (ids[0], vectors[0])
    assert added == len(kept) == new.count()
    assert new.query(query_embeddings=[proof[1]], n_results=1)["ids"][0][0] == proof[0]
    source.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept.values()), encoding="utf-8"
    )
    meta.update(
        document_count=added,
        documents_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        privacy_derived_snapshot=True,
        privacy_withheld_documents=len(removed),
        embedding_vectors_reused=True,
        embedding_inference_runs=0,
    )
    (new_path / "index_manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    lex = data / "lexical_index_review_2025_2026/reviews.sqlite"
    with sqlite3.connect(lex) as c:
        c.execute("PRAGMA secure_delete=ON")
        for rid in removed:
            c.execute("DELETE FROM reviews_fts WHERE review_id=?", (rid,))
            c.execute("DELETE FROM review_aspects WHERE review_id=?", (rid,))
            c.execute("DELETE FROM reviews WHERE review_id=?", (rid,))
        c.execute("INSERT INTO reviews_fts(reviews_fts) VALUES('optimize')")
        c.commit()
        c.execute("VACUUM")
        assert c.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == added
    lm_path = lex.parent / "index_manifest.json"
    lm = json.loads(lm_path.read_text())
    lm.update(
        document_count=added,
        source_sha256=meta["documents_sha256"],
        privacy_withheld_documents=len(removed),
    )
    lm_path.write_text(json.dumps(lm, indent=2) + "\n")
    result = {
        "status": "PASS",
        "original_count": len(docs),
        "portable_count": added,
        "withheld_contact_ids": sorted(removed),
        "ids_of_retained_documents_unchanged": True,
        "embedding_dimensions": meta["dimension"],
        "embedding_model_hash": meta["model_hash"],
        "new_vectors_generated": 0,
        "sample_stored_vector_nearest_id": "PASS",
        "accepted_index_modified": False,
        "explicit_maintenance_only": True,
    }
    Path("/release-output/privacy_rag_derivation.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(json.dumps({k: v for k, v in result.items() if k != "withheld_contact_ids"}))


if __name__ == "__main__":
    main()

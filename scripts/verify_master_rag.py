"""Read current accepted stores; never embed, rebuild, upsert, or delete."""

import json
import sqlite3
from pathlib import Path

from src.foody.review_paths import DOCUMENTS
from src.foody.review_runtime import LEXICAL, VECTOR
from src.rag.vector_store import client


def main():
    review_id = "live_1f20427c00824893a9e75f6a02fce970"
    manifest = json.loads((VECTOR / "index_manifest.json").read_text())
    collection = client(VECTOR).get_collection(manifest["collection"])
    found = collection.get(ids=[review_id], include=["documents", "metadatas"])
    assert found["ids"] == [review_id]
    with sqlite3.connect(
        "file:" + str((LEXICAL / "reviews.sqlite").resolve()) + "?mode=ro", uri=True
    ) as conn:
        count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        assert (
            conn.execute("SELECT COUNT(*) FROM reviews WHERE review_id=?", (review_id,)).fetchone()[
                0
            ]
            == 1
        )
        assert (
            conn.execute("SELECT text FROM reviews_fts WHERE review_id=?", (review_id,)).fetchone()[
                0
            ]
            == found["documents"][0]
        )
    ids = []
    with DOCUMENTS.open(encoding="utf-8") as source:
        for line in source:
            ids.append(json.loads(line)["id"])
    assert len(ids) == len(set(ids)) == count == collection.count() == manifest["document_count"]
    assert ids.count(review_id) == 1
    result = {
        "status": "PASS",
        "review_id": review_id,
        "bm25": count,
        "chroma": collection.count(),
        "source_documents": len(ids),
        "duplicate_document_ids": 0,
        "new_review_in_both_stores": True,
        "collection": manifest["collection"],
        "model_hash": manifest["model_hash"],
        "rebuild_performed": False,
    }
    Path("/tmp/foody-master-rag.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

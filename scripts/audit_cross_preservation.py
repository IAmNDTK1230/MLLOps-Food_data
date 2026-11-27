"""Read-only full-row preservation and incremental-index evidence audit."""

import csv
import hashlib
import json
from pathlib import Path

from src.foody.review_runtime import VECTOR
from src.rag.vector_store import client
from src.warehouse.loader import connection


def main():
    root = Path("reports/cross_chat")
    before = json.loads((root / "generation_baseline.json").read_text(encoding="utf-8"))
    after = {}
    with connection() as conn:
        for table, key in [
            ("fact_order", "order_id"),
            ("fact_review_v2", "review_id"),
            ("fact_review_aspect", "review_id,aspect,model_version"),
        ]:
            h = hashlib.sha256()
            n = 0
            with conn.cursor(name="preserve_" + table) as cur:
                cur.execute("SELECT row_to_json(t)::text FROM " + table + " t ORDER BY " + key)
                for row in cur:
                    h.update(row[0].encode())
                    h.update(b"\n")
                    n += 1
            after[table] = {"rows": n, "sha256": h.hexdigest()}
        assert after == before["canonical_fingerprints"], "Accepted canonical data changed"
        audit = json.loads(
            (root / "live_reconciliation_first_sync.json").read_text(encoding="utf-8")
        )
        info = json.loads((VECTOR / "index_manifest.json").read_text())
        collection = client(VECTOR).get_collection(info["collection"])
        ids = set(collection.get(include=[])["ids"])
        assert (
            len(ids) == audit["eligible_canonical_count"]
            and hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()
            == audit["eligible_ids_sha256"]
        )
        docs = audit["pending_lexical_documents"]
        found = collection.get(ids=[d["id"] for d in docs], include=["documents", "metadatas"])
        lookup = dict(zip(found["ids"], found["documents"], strict=False))
        for d in docs:
            row = conn.execute(
                "SELECT review_text FROM fact_review_v2 WHERE review_id=%s", (d["id"],)
            ).fetchone()
            assert row[0] == lookup[d["id"]] == d["text"]
    mapping_path = Path("reports/paired_import/collision_mapping.csv")
    mapping = list(csv.DictReader(mapping_path.open(encoding="utf-8-sig")))
    expected = json.loads(
        Path("reports/paired_import/applied_import.json").read_text(encoding="utf-8")
    )["resolved_collisions"]
    assert {r["source_order_id"]: r["canonical_order_id"] for r in mapping} == {
        r["source_order_id"]: r["canonical_order_id"] for r in expected
    }
    result = {
        "status": "PASS",
        "before": before["canonical_fingerprints"],
        "after": after,
        "canonical_rows_and_predictions_unchanged": True,
        "collision_mappings_verified": len(mapping),
        "collision_mapping_sha256": hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
        "new_live_vectors_raw_text_verified": len(docs),
        "eligible_canonical_count": len(ids),
        "chroma_count": collection.count(),
        "eligible_ids_sha256": audit["eligible_ids_sha256"],
        "canonical_data_writes": 0,
    }
    Path("/tmp/plain_text_preservation.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()

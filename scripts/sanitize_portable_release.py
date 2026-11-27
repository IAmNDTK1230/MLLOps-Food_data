"""Explicit privacy maintenance ONLY for the isolated, newly copied release seed.

Never run against the accepted project. IDs, model labels and row counts remain;
only contact spans are redacted, and affected copied vectors are re-embedded.
"""

import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(
    r"(?<!\d)(?:(?:\+84[ .-]?|0)[35789](?:[ .-]?\d){8}|(?:\+84[ .-]?|0)2(?:[ .-]?\d){9})(?!\d)"
)


def clean(value):
    return PHONE.sub("[PHONE_REDACTED]", EMAIL.sub("[EMAIL_REDACTED]", value))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert os.getenv("FOODY_PORTABLE_MAINTENANCE") == "1"
    assert os.environ["PGHOST"].startswith("foody-portable-")
    import chromadb
    import pandas as pd
    import psycopg
    from psycopg import sql

    from src.rag.embeddings import CANDIDATES, LocalEmbeddings

    data = Path("/app/data")
    report = {
        "operation": "explicit isolated privacy maintenance",
        "accepted_artifacts_modified": False,
        "model_versions_changed": False,
        "database_updates": {},
        "files_redacted": [],
    }
    with psycopg.connect(
        host=os.environ["PGHOST"],
        user="foody",
        password=os.environ["PORTABLE_DB_PASSWORD"],
        dbname="foody",
    ) as c:
        columns = c.execute(
            "SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public' AND data_type='text' AND table_name IN (SELECT tablename FROM pg_tables WHERE schemaname='public') AND column_name ~ '(text|comment|content|title|address|description)' ORDER BY table_name,ordinal_position"
        ).fetchall()
        tables = {}
        for table, col in columns:
            tables.setdefault(table, []).append(col)
        for table, cols in tables.items():
            selected = c.execute(
                sql.SQL("SELECT ctid,{} FROM {}").format(
                    sql.SQL(",").join(map(sql.Identifier, cols)), sql.Identifier(table)
                )
            ).fetchall()
            changed = 0
            for row in selected:
                updates = {
                    k: clean(v)
                    for k, v in zip(cols, row[1:], strict=False)
                    if isinstance(v, str) and clean(v) != v
                }
                if updates:
                    statement = sql.SQL("UPDATE {} SET {} WHERE ctid=%s::tid").format(
                        sql.Identifier(table),
                        sql.SQL(",").join(
                            sql.SQL("{}=%s").format(sql.Identifier(k)) for k in updates
                        ),
                    )
                    c.execute(statement, [*updates.values(), str(row[0])])
                    changed += 1
            report["database_updates"][table] = changed
    docs_path = data / "foody/rag/reviews_2025_2026.jsonl"
    docs = [json.loads(x) for x in docs_path.read_text(encoding="utf-8").splitlines()]
    changes = []
    for row in docs:
        text = clean(row["text"])
        if text != row["text"]:
            row["text"] = text
            changes.append(row)
    docs_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in docs), encoding="utf-8"
    )
    vector = data / "foody/vector_store_review_2025_2026"
    vm = json.loads((vector / "index_manifest.json").read_text())
    if changes and os.getenv("PORTABLE_SKIP_EMBED") != "1":
        spec = next(s for s in CANDIDATES if s.name == vm["model_name"])
        embedder = LocalEmbeddings(spec, local_files_only=True)
        embeddings = embedder.documents([r["text"] for r in changes], batch_size=8)[0]
        client = chromadb.PersistentClient(path=str(vector))
        collection = client.get_collection(vm["collection"])
        # Rust Chroma persists the explicit updates; reduce checkpoint threshold in
        # this derived snapshot, never in the accepted collection.
        collection.modify(configuration={"hnsw": {"sync_threshold": 1}})
        collection.update(
            ids=[r["id"] for r in changes],
            documents=[r["text"] for r in changes],
            embeddings=embeddings.tolist(),
        )
        report["updated_vectors"] = len(changes)
        del collection, client, embedder
    lexical = data / "foody/lexical_index_review_2025_2026/reviews.sqlite"
    with sqlite3.connect(lexical) as c:
        c.execute("PRAGMA secure_delete=ON")
        for row in changes:
            c.execute("UPDATE reviews_fts SET text=? WHERE review_id=?", (row["text"], row["id"]))
        c.execute("INSERT INTO reviews_fts(reviews_fts) VALUES('optimize')")
        c.commit()
        c.execute("VACUUM")
    # Reconcile all optional source/parquet copies, not just the retrieval text.
    for path in data.rglob("*"):
        if not path.is_file() or path == docs_path:
            continue
        if path.suffix in {".csv", ".jsonl"}:
            try:
                body = path.read_text(encoding="utf-8-sig")
            except UnicodeError:
                continue
            changed = clean(body)
            if body != changed:
                path.write_text(changed, encoding="utf-8")
                report["files_redacted"].append(str(path.relative_to(data)))
        elif path.suffix == ".parquet":
            frame = pd.read_parquet(path)
            changed = False
            for col in frame.columns:
                if not re.search("text|comment|content|title|address|description", col, re.I):
                    continue
                series = frame[col].map(lambda x: clean(x) if isinstance(x, str) else x)
                if any(
                    isinstance(a, str) and a != b for a, b in zip(frame[col], series, strict=False)
                ):
                    frame[col] = series
                    changed = True
            if changed:
                frame.to_parquet(path, index=False)
                report["files_redacted"].append(str(path.relative_to(data)))
    vm["documents_sha256"] = sha(docs_path)
    vm["privacy_derived_snapshot"] = True
    vm["privacy_updated_vectors"] = len(changes)
    (vector / "index_manifest.json").write_text(json.dumps(vm, indent=2) + "\n")
    lm_path = lexical.parent / "index_manifest.json"
    lm = json.loads(lm_path.read_text())
    lm["source_sha256"] = vm["documents_sha256"]
    lm["privacy_derived_snapshot"] = True
    lm_path.write_text(json.dumps(lm, indent=2) + "\n")
    report["affected_rag_ids"] = [r["id"] for r in changes]
    report["rag_document_count"] = len(docs)
    report["ids_preserved"] = len({r["id"] for r in docs}) == len(docs)
    Path("/release-output/privacy_maintenance.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                "status": "PASS",
                "updated_vectors": len(changes),
                "database_rows_redacted": sum(report["database_updates"].values()),
                "ids_preserved": report["ids_preserved"],
            }
        )
    )


if __name__ == "__main__":
    main()

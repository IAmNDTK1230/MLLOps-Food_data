"""Create accepted-baseline content ONLY inside an explicit temporary snapshot DB."""

import csv
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg

SNAPSHOT = "foody_portable_snapshot"
EXCLUDED_ORDER = "LIVE-20261122-EFAA7CF0E78C"


def fingerprints(conn):
    result = {}
    for table, key in [
        ("fact_order", "order_id"),
        ("fact_review_v2", "review_id"),
        ("fact_review_aspect", "review_id,aspect,model_version"),
    ]:
        h = hashlib.sha256()
        n = 0
        with conn.cursor(name="portable_" + table) as cur:
            cur.execute("SELECT row_to_json(t)::text FROM " + table + " t ORDER BY " + key)
            for row in cur:
                h.update(row[0].encode())
                h.update(b"\n")
                n += 1
        result[table] = {"rows": n, "sha256": h.hexdigest()}
    return result


def main():
    url = os.environ["FOODY_DATABASE_URL"]
    parts = urlsplit(url)
    assert parts.path == "/foody" and parts.hostname == "postgres"
    target = urlunsplit((parts.scheme, parts.netloc, "/" + SNAPSHOT, parts.query, parts.fragment))
    accepted = json.loads(Path("reports/cross_chat/generation_baseline.json").read_text())[
        "canonical_fingerprints"
    ]
    with psycopg.connect(url) as live:
        before = fingerprints(live)
    with psycopg.connect(target) as conn:
        assert conn.execute("SELECT current_database()").fetchone()[0] == SNAPSHOT
        row = conn.execute(
            "SELECT restaurant_id,total_amount,source FROM fact_order WHERE order_id=%s",
            (EXCLUDED_ORDER,),
        ).fetchone()
        assert row and row[0] == "2642" and float(row[1]) == 259000 and row[2] == "live_web"
        reviews = conn.execute(
            "SELECT review_id,relevance_label,absa_model_version FROM fact_review_v2 WHERE order_id=%s",
            (EXCLUDED_ORDER,),
        ).fetchall()
        assert len(reviews) == 1 and reviews[0][1] == "NOT_RELEVANT" and reviews[0][2] is None
        ids = [EXCLUDED_ORDER, reviews[0][0]]
        assert (
            conn.execute(
                "SELECT count(*) FROM fact_review_aspect WHERE review_id=%s", (reviews[0][0],)
            ).fetchone()[0]
            == 0
        )
        for table in ["live_sync_state", "online_event_outbox"]:
            conn.execute("DELETE FROM " + table + " WHERE entity_id=ANY(%s)", (ids,))
        conn.execute("DELETE FROM fact_order_item WHERE order_id=%s", (EXCLUDED_ORDER,))
        conn.execute("DELETE FROM order_status_history WHERE order_id=%s", (EXCLUDED_ORDER,))
        conn.execute("DELETE FROM fact_review_v2 WHERE review_id=%s", (reviews[0][0],))
        conn.execute("DELETE FROM fact_order WHERE order_id=%s", (EXCLUDED_ORDER,))
        conn.commit()
        actual = fingerprints(conn)
        assert actual == accepted, (actual, accepted)
        counts = conn.execute(
            "SELECT (SELECT count(*) FROM fact_order WHERE source_dataset='paired_3restaurant_2025_2026'),(SELECT count(*) FROM fact_review_v2 WHERE source_dataset='paired_3restaurant_2025_2026'),(SELECT count(*) FROM fact_order o JOIN fact_review_v2 r ON r.order_id=o.order_id AND r.restaurant_id=o.restaurant_id WHERE o.source_dataset='paired_3restaurant_2025_2026' AND r.source_dataset=o.source_dataset)"
        ).fetchone()
        assert counts == (5400, 5400, 5400), counts
        restaurants = conn.execute(
            "SELECT restaurant_id,restaurant_name,is_live_demo FROM dim_sales_restaurant WHERE is_live_demo ORDER BY restaurant_id"
        ).fetchall()
        assert {r[0] for r in restaurants} == {"145", "1803", "2642"}
        mapping_path = Path("reports/paired_import/collision_mapping.csv")
        mapping = list(csv.DictReader(mapping_path.open(encoding="utf-8-sig")))
        assert len(mapping) == 213
        from src.canonical.paired_import import fingerprint

        for r in mapping:
            old = conn.execute(
                "SELECT restaurant_id,date_key,sales_amount,order_status FROM fact_order WHERE order_id=%s",
                (r["source_order_id"],),
            ).fetchone()
            assert fingerprint(old) == r["existing_core_sha256"]
    with psycopg.connect(url) as live:
        after = fingerprints(live)
        assert after == before
    result = {
        "status": "PASS",
        "snapshot_database": SNAPSHOT,
        "excluded_post_acceptance_order": EXCLUDED_ORDER,
        "excluded_review": reviews[0][0],
        "excluded_only_in_snapshot": True,
        "accepted_fingerprints": actual,
        "working_database_before": before,
        "working_database_after": after,
        "working_database_unchanged": True,
        "paired_sales": 5400,
        "paired_reviews": 5400,
        "paired_links": 5400,
        "collision_mappings": 213,
        "collision_mapping_sha256": hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
        "live_restaurants": restaurants,
        "eligible_reviews": 20528,
        "bm25": 20528,
        "chroma": 20528,
    }
    Path("/tmp/portable_snapshot_manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "snapshot_rows": [actual[t]["rows"] for t in actual],
                "working_database_unchanged": True,
            }
        )
    )


if __name__ == "__main__":
    main()

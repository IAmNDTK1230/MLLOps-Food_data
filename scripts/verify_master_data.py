"""Read-only canonical preservation and new demo-pair verification."""

import json
from pathlib import Path

import psycopg

from scripts.configure_ai_readonly import read

ORDER = "LIVE-20261123-4941C42A39F6"


def main():
    before = json.loads(Path("reports/implementation/pre_live_fingerprints.json").read_text())
    env = read(Path(".env.demo"))
    result = {}
    with psycopg.connect(
        host="127.0.0.1",
        port=env.get("FOODY_POSTGRES_PORT", 5433),
        user="foody",
        password=env["FOODY_DB_PASSWORD"],
        dbname="foody",
        connect_timeout=5,
    ) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        for table, key in [
            ("fact_order", "order_id"),
            ("fact_review_v2", "review_id"),
            ("fact_review_aspect", "review_id"),
        ]:
            query = (
                f"SELECT COUNT(*),md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY t.{key},to_jsonb(t)::text)) FROM {table} t WHERE source='historical'"
                if table != "fact_review_aspect"
                else "SELECT COUNT(*),md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY t.review_id,to_jsonb(t)::text)) FROM fact_review_aspect t JOIN fact_review_v2 r USING(review_id) WHERE r.source='historical'"
            )
            result[table] = dict(
                zip(("rows", "fingerprint"), conn.execute(query).fetchone(), strict=False)
            )
            assert result[table] == before[table], "Historical fingerprint changed: " + table
        result["current_counts"] = list(
            conn.execute(
                "SELECT (SELECT COUNT(*) FROM fact_order),(SELECT COUNT(*) FROM fact_review_v2),(SELECT COUNT(*) FROM fact_review_aspect)"
            ).fetchone()
        )
        assert result["current_counts"][:2] == [
            before["current_counts"][0] + 1,
            before["current_counts"][1] + 1,
        ]
        row = conn.execute(
            "SELECT o.order_id,o.order_status,o.total_amount,r.review_id,r.order_id,r.overall_sentiment,r.relevance_label,r.absa_model_version FROM fact_order o JOIN fact_review_v2 r USING(order_id) WHERE o.order_id=%s",
            (ORDER,),
        ).fetchone()
        assert (
            row
            and row[1] == "DELIVERED"
            and row[3]
            and row[4] == ORDER
            and row[5] == "POSITIVE"
            and row[6] == "RELEVANT"
            and row[7]
        )
        result["new_pair"] = dict(
            zip(
                (
                    "order_id",
                    "status",
                    "amount",
                    "review_id",
                    "linked_order_id",
                    "sentiment",
                    "relevance",
                    "model_version",
                ),
                row,
                strict=False,
            )
        )
        events = conn.execute(
            "SELECT event_sequence,event_type,published_at IS NOT NULL,last_error_category FROM online_event_outbox WHERE entity_id=%s OR payload->'review'->>'order_id'=%s ORDER BY event_sequence",
            (ORDER, ORDER),
        ).fetchall()
        assert len(events) == 5 and [v[1] for v in events] == [
            "ORDER_CREATED",
            "STATUS_CHANGED",
            "STATUS_CHANGED",
            "ORDER_DELIVERED",
            "REVIEW_SUBMITTED",
        ]
        result["new_pair"]["events"] = events
        result["pending_events"] = conn.execute(
            "SELECT COUNT(*) FROM online_event_outbox WHERE published_at IS NULL"
        ).fetchone()[0]
        result["enriched_not_marked_irrelevant"] = conn.execute(
            "SELECT COUNT(*) FROM fact_review_v2 WHERE absa_model_version IS NOT NULL AND relevance_label IS DISTINCT FROM 'NOT_RELEVANT'"
        ).fetchone()[0]
        result["historical_rows_unchanged"] = True
    result["status"] = "PASS"
    Path("reports/implementation/data_preservation.json").write_text(
        json.dumps(result, indent=2, default=str) + "\n"
    )
    print(json.dumps(result, default=str))


if __name__ == "__main__":
    main()

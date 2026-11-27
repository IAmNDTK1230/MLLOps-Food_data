"""Export the accepted canonical facts with server-enforced read-only SQL."""

from __future__ import annotations

import csv
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/cloud_export"
NULL = "\\N"


def fingerprint(conn, table, key, predicate):
    h = hashlib.sha256()
    count = 0
    query = sql.SQL("SELECT row_to_json(t)::text FROM {} t WHERE {} ORDER BY {}").format(
        sql.Identifier(table), predicate, sql.Identifier(key)
    )
    with conn.cursor(name="export_fingerprint_" + table) as cur:
        cur.execute(query)
        for row in cur:
            h.update(row[0].encode("utf-8"))
            h.update(b"\n")
            count += 1
    return {"rows": count, "sha256": h.hexdigest()}


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    baseline = json.loads((ROOT / "database/snapshot_manifest.json").read_text(encoding="utf-8"))
    excluded_order = baseline["excluded_post_acceptance_order"]
    excluded_review = baseline["excluded_review"]
    settings = {}
    for line in (ROOT / ".env.demo").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            settings[k] = v
    OUT.mkdir(parents=True, exist_ok=True)
    artifacts = []
    staged = []
    paired_orders = {}
    paired_reviews = 0
    mapping = list(
        csv.DictReader(
            (ROOT / "reports/paired_import/collision_mapping.csv").open(
                encoding="utf-8-sig", newline=""
            )
        )
    )
    order_where = sql.SQL("t.order_id <> {}").format(sql.Literal(excluded_order))
    review_where = sql.SQL("t.review_id <> {} AND (t.order_id IS NULL OR t.order_id <> {})").format(
        sql.Literal(excluded_review), sql.Literal(excluded_order)
    )
    specs = [
        (
            "fact_order",
            "order_id",
            "orders_canonical.csv",
            order_where,
            [
                ("restaurant_name", "s.restaurant_name", "text"),
                ("canonical_order_id", "t.order_id", "text"),
                ("order_date", "d.calendar_date", "date"),
            ],
        ),
        (
            "fact_review_v2",
            "review_id",
            "reviews_canonical.csv",
            review_where,
            [
                ("restaurant_name", "s.restaurant_name", "text"),
                ("canonical_order_id", "t.order_id", "text"),
                ("review_date", "d.calendar_date", "date"),
                ("comment", "t.review_text", "text"),
            ],
        ),
    ]
    try:
        # This connection cannot execute DDL/DML, even if later code is changed.
        with psycopg.connect(
            host="127.0.0.1",
            port=int(settings.get("FOODY_POSTGRES_PORT", "5433")),
            user="foody",
            dbname="foody",
            password=settings["FOODY_DB_PASSWORD"],
            options="-c default_transaction_read_only=on -c timezone=UTC -c client_encoding=UTF8",
        ) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            assert conn.execute("SHOW transaction_read_only").fetchone()[0] == "on"
            assert conn.execute("SHOW client_encoding").fetchone()[0] == "UTF8"
            db_snapshot = conn.execute("SELECT pg_current_snapshot()::text").fetchone()[0]
            before = {}
            for table, key, filename, predicate, extra in specs:
                current_total = conn.execute(
                    sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
                ).fetchone()[0]
                selected = fingerprint(conn, table, key, predicate)
                assert selected == baseline["accepted_fingerprints"][table], (
                    table,
                    "Accepted canonical fingerprint differs",
                    selected,
                )
                before[table] = fingerprint(conn, table, key, sql.SQL("TRUE"))
                rows = conn.execute(
                    """SELECT column_name,data_type,udt_name,is_nullable
                    FROM information_schema.columns WHERE table_schema='public'
                    AND table_name=%s ORDER BY ordinal_position""",
                    (table,),
                ).fetchall()
                raw_names = [r[0] for r in rows]
                fields = [sql.SQL("t.{}").format(sql.Identifier(n)) for n in raw_names]
                column_info = [
                    {
                        "name": n,
                        "postgres_type": dtype,
                        "postgres_udt": udt,
                        "canonical_table_field": True,
                        "nullable": nullable == "YES",
                    }
                    for n, dtype, udt, nullable in rows
                ]
                for name, expression, dtype in extra:
                    if name not in raw_names:
                        fields.append(
                            sql.SQL("{} AS {}").format(sql.SQL(expression), sql.Identifier(name))
                        )
                        column_info.append(
                            {
                                "name": name,
                                "postgres_type": dtype,
                                "canonical_table_field": False,
                                "expression": expression,
                            }
                        )
                columns = [c["name"] for c in column_info]
                query = sql.SQL("""SELECT {} FROM {} t
                    LEFT JOIN dim_sales_restaurant s ON s.restaurant_id=t.restaurant_id
                    LEFT JOIN dim_date d ON d.date_key=t.date_key WHERE {} ORDER BY t.{}""").format(
                    sql.SQL(",").join(fields), sql.Identifier(table), predicate, sql.Identifier(key)
                )
                joined_count = conn.execute(
                    sql.SQL("SELECT count(*) FROM ({}) exported").format(query)
                ).fetchone()[0]
                assert joined_count == selected["rows"]
                final = OUT / filename
                partial = final.with_suffix(".csv.partial")
                staged.append((partial, final))
                copy_query = sql.SQL(
                    "COPY ({}) TO STDOUT WITH (FORMAT CSV, HEADER TRUE, ENCODING {}, NULL {}, FORCE_QUOTE *)"
                ).format(query, sql.Literal("UTF8"), sql.Literal(NULL))
                with partial.open("wb") as stream, conn.cursor() as cur:
                    with cur.copy(copy_query) as copy:
                        for block in copy:
                            stream.write(block)
                count = 0
                seen = set()
                null_names = 0
                null_review_timestamps = 0
                linked = 0
                with partial.open("r", encoding="utf-8", newline="") as stream:
                    reader = csv.DictReader(stream)
                    assert reader.fieldnames == columns
                    for row in reader:
                        assert None not in row and all(v is not None for v in row.values())
                        assert row[key] not in seen
                        seen.add(row[key])
                        assert row["canonical_order_id"] == row["order_id"]
                        assert row["order_id"] != excluded_order
                        null_names += row["restaurant_name"] == NULL
                        if table == "fact_order":
                            if row.get("source_dataset") == "paired_3restaurant_2025_2026":
                                paired_orders[row["order_id"]] = (
                                    row["restaurant_id"],
                                    row["source_order_id"],
                                )
                        else:
                            assert (
                                row["review_id"] != excluded_review
                                and row["comment"] == row["review_text"]
                            )
                            null_review_timestamps += row["review_timestamp"] == NULL
                            linked += row["order_id"] != NULL
                            if row.get("source_dataset") == "paired_3restaurant_2025_2026":
                                assert paired_orders[row["order_id"]] == (
                                    row["restaurant_id"],
                                    row["source_order_id"],
                                )
                                paired_reviews += 1
                        count += 1
                assert count == selected["rows"] == joined_count and len(seen) == count
                artifacts.append(
                    {
                        "file": filename,
                        "source_table": table,
                        "rows": count,
                        "current_postgres_table_rows": current_total,
                        "excluded_post_acceptance_rows": current_total - count,
                        "columns": columns,
                        "column_details": column_info,
                        "bytes": partial.stat().st_size,
                        "sha256": file_hash(partial),
                        "unique_primary_keys": len(seen),
                        "null_restaurant_names": null_names,
                        "accepted_canonical_fingerprint": selected,
                        **(
                            {
                                "null_source_review_timestamps": null_review_timestamps,
                                "reviews_with_order_link": linked,
                            }
                            if table == "fact_review_v2"
                            else {}
                        ),
                    }
                )
            assert len(paired_orders) == paired_reviews == 5400
            assert len(mapping) == 213
            for row in mapping:
                assert paired_orders[row["canonical_order_id"]] == (
                    row["restaurant_id"],
                    row["source_order_id"],
                )
            after = {
                table: fingerprint(conn, table, key, sql.SQL("TRUE")) for table, key, *_ in specs
            }
            assert before == after
            assert conn.execute("SHOW transaction_read_only").fetchone()[0] == "on"
            # End the read-only transaction without committing any changes.
            conn.rollback()
        for partial, final in staged:
            os.replace(partial, final)
        report = {
            "status": "PASS",
            "exported_at_utc": datetime.now(UTC).isoformat(),
            "database": "foody",
            "postgres_snapshot": db_snapshot,
            "transaction": "REPEATABLE READ, READ ONLY; default_transaction_read_only=on; rolled back",
            "database_modified": False,
            "zip_created": False,
            "selection": "Full accepted canonical facts; no status/relevance/model-enrichment filter",
            "excluded_post_acceptance_order_id": excluded_order,
            "excluded_post_acceptance_review_id": excluded_review,
            "exclusion_authority": "Existing accepted-baseline snapshot manifest; excluded rows remain in PostgreSQL",
            "csv": {
                "encoding": "UTF-8 without BOM",
                "delimiter": ",",
                "quote": '"',
                "header": True,
                "null_marker": NULL,
                "record_separator": "LF",
                "multiline_fields": "CSV quoted; count records using a CSV parser",
                "timestamp_timezone": "UTC; stored source timestamps preserved",
                "missing_timestamps": "NULL preserved; review_date is supplied separately; no invented times",
                "rating": "Original canonical rating values/scales retained without normalization",
            },
            "paired_sales": len(paired_orders),
            "paired_reviews": paired_reviews,
            "paired_links_verified": 5400,
            "collision_mappings_verified": len(mapping),
            "postgres_fingerprints_before": before,
            "postgres_fingerprints_after": after,
            "files": artifacts,
        }
        manifest = OUT / "export_manifest.json"
        manifest.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "database_modified": False,
                    "files": [
                        {
                            k: f[k]
                            for k in (
                                "file",
                                "rows",
                                "current_postgres_table_rows",
                                "excluded_post_acceptance_rows",
                                "columns",
                                "bytes",
                                "sha256",
                            )
                        }
                        for f in artifacts
                    ],
                },
                ensure_ascii=True,
            )
        )
    finally:
        for partial, _ in staged:
            if partial.exists():
                partial.unlink()


if __name__ == "__main__":
    main()

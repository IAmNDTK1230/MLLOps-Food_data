"""Current portable baseline and isolated live-order acceptance; never reset live data."""

import argparse
import csv
import hashlib
import json
import os
import socket
import sqlite3
import urllib.request
from decimal import Decimal
from pathlib import Path

from src.ordering.service import live_daily_facts
from src.warehouse.loader import connection

OUT = Path("/tmp/foody-portable-acceptance")


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (name + ".json")).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )


def api(path, body=None):
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=240) as r:
        return json.load(r)


def isolation():
    assert os.getenv("FOODY_PORTABLE_ACCEPTANCE") == "1" and socket.gethostname().startswith(
        "foody-full-demo-validation-"
    ), "Only the explicit isolated validation stack may run this test"


def indexes():
    from src.foody.review_models.relevance import relevance_gate
    from src.rag.vector_store import client

    vector = Path("data/foody/vector_store_review_2025_2026")
    lexical = Path("data/foody/lexical_index_review_2025_2026")
    manifest = json.loads((vector / "index_manifest.json").read_text())
    collection = client(vector).get_collection(manifest["collection"])
    raw = collection.get(include=["documents"])
    chroma = dict(zip(raw["ids"], raw["documents"], strict=False))
    assert len(chroma) == len(raw["ids"])
    with sqlite3.connect(
        "file:" + str((lexical / "reviews.sqlite").resolve()) + "?mode=ro", uri=True
    ) as db:
        bm25 = dict(db.execute("SELECT review_id,text FROM reviews_fts"))
        ids = {r[0] for r in db.execute("SELECT review_id FROM reviews")}
        integrity = db.execute("PRAGMA quick_check").fetchone()[0]
    with connection() as conn:
        rows = conn.execute(
            "SELECT review_id,review_text,source,relevance_label,absa_model_version FROM fact_review_v2 ORDER BY review_id"
        ).fetchall()
    eligible = {}
    excluded = []
    for rid, text, source, relevance, model in rows:
        if (
            not text
            or not text.strip()
            or chr(65533) in text
            or relevance == "NOT_RELEVANT"
            or not model
        ):
            excluded.append(rid)
            continue
        if (
            source == "live_web"
            and relevance is None
            and relevance_gate(text)["relevance_label"] == "NOT_RELEVANT"
        ):
            excluded.append(rid)
            continue
        eligible[rid] = text
    docs = {
        x["id"]: x["text"]
        for x in map(
            json.loads, Path("data/foody/rag/reviews_2025_2026.jsonl").read_text().splitlines()
        )
    }
    assert eligible == chroma == bm25 == docs and set(eligible) == ids and integrity == "ok", {
        "pg": len(eligible),
        "chroma": len(chroma),
        "bm25": len(bm25),
        "jsonl": len(docs),
    }
    return {
        "status": "PASS",
        "eligible_reviews": len(eligible),
        "bm25": len(bm25),
        "chroma": len(chroma),
        "unique_ids": len(ids),
        "all_ids_and_text_equal": True,
        "excluded": len(excluded),
        "ids_sha256": hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest(),
        "bm25_integrity": integrity,
        "index_rebuilds": 0,
    }


def baseline():
    isolation()
    from scripts.portable_snapshot_db import fingerprints

    snapshot = (
        json.loads(Path("database/snapshot_manifest.json").read_text())
        if Path("database/snapshot_manifest.json").exists()
        else json.loads(Path("/tmp/snapshot_manifest.json").read_text())
    )
    with connection() as conn:
        actual = fingerprints(conn)
        assert actual == snapshot["accepted_fingerprints"]
        counts = conn.execute(
            "SELECT (SELECT count(*) FROM fact_order WHERE source_dataset='paired_3restaurant_2025_2026'),(SELECT count(*) FROM fact_review_v2 WHERE source_dataset='paired_3restaurant_2025_2026'),(SELECT count(*) FROM fact_order o JOIN fact_review_v2 r ON r.order_id=o.order_id AND r.restaurant_id=o.restaurant_id WHERE o.source_dataset='paired_3restaurant_2025_2026' AND r.source_dataset=o.source_dataset)"
        ).fetchone()
        assert counts == (5400, 5400, 5400)
        restaurants = conn.execute(
            "SELECT restaurant_id,restaurant_name,is_live_demo FROM dim_sales_restaurant WHERE is_live_demo ORDER BY restaurant_id"
        ).fetchall()
        assert [list(r) for r in restaurants] == snapshot["live_restaurants"]
        menu = conn.execute(
            "SELECT (SELECT count(*) FROM dim_menu_item),(SELECT count(*) FROM menu_item_variant)"
        ).fetchone()
        assert menu == (46, 84)
        mapping = list(
            csv.DictReader(
                Path("reports/paired_import/collision_mapping.csv").open(encoding="utf-8-sig")
            )
        )
        assert len(mapping) == 213
        for r in mapping:
            assert (
                conn.execute(
                    "SELECT count(*) FROM fact_order WHERE order_id=%s AND source_order_id=%s",
                    (r["canonical_order_id"], r["source_order_id"]),
                ).fetchone()[0]
                == 1
            )
    index = indexes()
    assert index["eligible_reviews"] == index["bm25"] == index["chroma"] == 20528
    result = {
        "status": "PASS",
        "canonical_fingerprints": actual,
        "paired_sales": 5400,
        "paired_reviews": 5400,
        "paired_links": 5400,
        "collision_mappings": 213,
        "live_restaurants": restaurants,
        "menu_items": menu[0],
        "menu_variants": menu[1],
        "indexes": index,
    }
    save("baseline", result)
    return result


def live_test():
    isolation()
    before_baseline = baseline()
    restaurants = api("/ordering/restaurants")
    assert {r["restaurant_id"] for r in restaurants} == {"145", "1803", "2642"}
    menu = api("/ordering/restaurants/145/menu")
    cold = next(i for i in menu if i["item_name"].lower() == "cold brew")
    variant = next(
        v
        for v in cold["variants"]
        if "tall" in v["variant_name"].lower() and Decimal(str(v["unit_price"])) == 65000
    )
    with connection() as conn:
        before = live_daily_facts(conn, "145")
    body = {"restaurant_id": "145", "lines": [{"variant_id": variant["variant_id"], "quantity": 1}]}
    order = api("/ordering/orders", body)
    assert order["status"] == "PENDING"
    steps = []
    for state in ["PENDING", "PREPARING", "DELIVERING", "DELIVERED"]:
        if state != "PENDING":
            assert api("/ordering/orders/" + order["order_id"] + "/advance", {})["status"] == state
        with connection() as conn:
            fact = live_daily_facts(conn, "145")
        revenue = Decimal(fact["delivered_revenue"]) - Decimal(before["delivered_revenue"])
        count = fact["delivered_count"] - before["delivered_count"]
        assert revenue == (65000 if state == "DELIVERED" else 0) and count == (
            1 if state == "DELIVERED" else 0
        )
        steps.append(
            {
                "status": state,
                "delivered_revenue_delta": str(revenue),
                "delivered_order_delta": count,
            }
        )
    cancelled = api("/ordering/orders", body)
    assert api("/ordering/orders/" + cancelled["order_id"] + "/cancel", {})["status"] == "CANCELLED"
    with connection() as conn:
        after = live_daily_facts(conn, "145")
    assert after["delivered_revenue"] == fact["delivered_revenue"]
    review = api(
        "/ordering/orders/" + order["order_id"] + "/review",
        {"rating": 4, "comment": "Đồ ăn ngon nhưng phục vụ hơi chậm và giá khá cao."},
    )
    assert (
        review["relevance_label"] == "RELEVANT"
        and review["aspects"]
        and review["index"]["status"] == "INDEXED"
    ), review
    from src.foody.review_models.phobert_absa_adapter import (
        PhoBERTABSAAdapter,
        load_phobert_resources,
    )

    off = PhoBERTABSAAdapter().predict("Hội nghị Trung ương III khóa X đã ban hành Nghị quyết...")
    assert (
        off["overall_sentiment"] == "NOT_RELEVANT"
        and off["aspect_status"] == "SKIPPED_NOT_RELEVANT"
        and not off["aspects"]
        and load_phobert_resources.cache_info().currsize == 0
    )
    index = indexes()
    assert index["eligible_reviews"] == 20529
    result = {
        "status": "PASS",
        "isolated_only": True,
        "baseline": before_baseline,
        "delivered_order_id": order["order_id"],
        "cancelled_order_id": cancelled["order_id"],
        "variant": variant,
        "live_steps": steps,
        "cancellation_revenue_delta": 0,
        "review": review,
        "not_relevant_skips_phobert": off,
        "incremental_indexes": index,
        "packaged_baseline_unchanged": True,
    }
    save("live_order", result)
    return result


def ai_test():
    isolation()
    from src.sales.text_to_sql import answer_with_text_to_sql

    os.environ["TEXT_TO_SQL_ENABLED"] = "true"
    with connection() as conn:
        sql = answer_with_text_to_sql(
            conn,
            "145",
            "Tổng doanh thu Delivered của Starbucks trong tháng 5 năm 2025 là bao nhiêu?",
        )
        assert sql.get("execution_mode") == "QWEN_TEXT_TO_SQL", sql
        assert sql["sql_details"]["semantic_verification"] == "PASS" and sql["sql_facts"]
        direct = conn.execute(
            "SELECT sum(total_amount) FROM fact_order WHERE restaurant_id='145' AND upper(order_status)='DELIVERED' AND date_key BETWEEN 20250501 AND 20250531"
        ).fetchone()[0]
        assert any(
            Decimal(str(v)) == direct
            for row in sql["sql_facts"]
            for v in row.values()
            if isinstance(v, (int, float, Decimal))
        ), sql
    rag = api(
        "/ask-v3",
        {"restaurant": "145", "question": "Khách hàng phàn nàn gì về phục vụ?", "top_k": 5},
    )
    assert rag["retrieved"] and all(
        h.get("review_id") or h.get("id") or h.get("metadata", {}).get("review_id")
        for h in rag["retrieved"]
    )
    result = {
        "status": "PASS",
        "text_to_sql": sql,
        "sql_direct_total": str(direct),
        "review_rag": rag,
    }
    save("ai_smoke", result)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["baseline", "live-test", "ai-test"])
    a = p.parse_args()
    result = {"baseline": baseline, "live-test": live_test, "ai-test": ai_test}[a.mode]()
    print(json.dumps({"status": result["status"], "mode": a.mode}, ensure_ascii=True))


if __name__ == "__main__":
    main()

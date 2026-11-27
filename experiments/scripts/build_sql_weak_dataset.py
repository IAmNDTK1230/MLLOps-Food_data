"""Explicit weak supervision: authored templates, local read-only verified SQL.

No raw review data, no model-generated targets, no production DB access. This is
an experimental SQLite proxy, not independent human production-PostgreSQL gold.
"""

import csv
import hashlib
import json
import sqlite3

from experiments.scripts.common import ROOT, identity, sha, write

SYSTEM = "Viết đúng một SELECT an toàn, chỉ trả SQL. Schema fact_order(restaurant_id TEXT, date_key INT YYYYMMDD, order_status TEXT, total_amount REAL, sales_amount REAL)."
SCENARIOS = {
    "count_all": ("đếm tất cả đơn", "COUNT(*)"),
    "count_delivered": ("đếm đơn giao thành công", "COUNT(*)"),
    "sum_delivered": (
        "tính doanh thu đơn giao thành công",
        "ROUND(SUM(COALESCE(total_amount,sales_amount)),2)",
    ),
    "average_value": (
        "tính giá trị đơn trung bình",
        "ROUND(AVG(COALESCE(total_amount,sales_amount)),2)",
    ),
    "max_value": ("tìm giá trị đơn lớn nhất", "MAX(COALESCE(total_amount,sales_amount))"),
    "min_value": ("tìm giá trị đơn nhỏ nhất", "MIN(COALESCE(total_amount,sales_amount))"),
    "cancelled_count": ("đếm các đơn đã hủy", "COUNT(*)"),
    "delivered_share": (
        "tính tỷ lệ phần trăm đơn giao thành công",
        "ROUND(100.0*SUM(CASE WHEN order_status='DELIVERED' THEN 1 ELSE 0 END)/COUNT(*),2)",
    ),
    "cancelled_value": (
        "tính tổng giá trị các đơn hủy",
        "ROUND(SUM(COALESCE(total_amount,sales_amount)),2)",
    ),
    "cancelled_share": (
        "tính tỷ lệ phần trăm đơn hủy",
        "ROUND(100.0*SUM(CASE WHEN order_status='CANCELLED' THEN 1 ELSE 0 END)/COUNT(*),2)",
    ),
    "status_breakdown": ("thống kê số đơn theo trạng thái", "order_status,COUNT(*)"),
}


def main():
    folder = ROOT / "experiments/datasets/private/sql_weak_v1"
    folder.mkdir(parents=True, exist_ok=True)
    source = ROOT / "data/cloud_export/orders_canonical.csv"
    db = folder / "canonical_snapshot.sqlite"
    if not db.exists():
        c = sqlite3.connect(db)
        c.execute(
            "CREATE TABLE fact_order(restaurant_id TEXT,date_key INT,order_status TEXT,total_amount REAL,sales_amount REAL)"
        )
        with source.open(encoding="utf-8-sig", newline="") as f:
            batch = []
            for row in csv.DictReader(f):

                def num(key, row=row):
                    return None if row[key] in ("", "\\N") else float(row[key])

                batch.append(
                    (
                        row["restaurant_id"],
                        int(row["date_key"]),
                        row["order_status"],
                        num("total_amount"),
                        num("sales_amount"),
                    )
                )
                if len(batch) >= 10000:
                    c.executemany("INSERT INTO fact_order VALUES(?,?,?,?,?)", batch)
                    batch = []
            if batch:
                c.executemany("INSERT INTO fact_order VALUES(?,?,?,?,?)", batch)
        c.execute("CREATE INDEX scope ON fact_order(restaurant_id,date_key)")
        c.commit()
        c.close()
    c = sqlite3.connect("file:" + str(db.resolve()) + "?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    candidates = [
        r[0]
        for r in c.execute(
            "SELECT restaurant_id FROM fact_order GROUP BY restaurant_id HAVING COUNT(*)>100 ORDER BY restaurant_id"
        )
    ]

    def entity_group(restaurant):
        return int(hashlib.sha256(restaurant.encode()).hexdigest(), 16) % 5

    parts = {
        "train": {
            "families": [
                "count_all",
                "count_delivered",
                "sum_delivered",
                "average_value",
                "max_value",
                "min_value",
            ],
            "groups": {0, 1, 2},
            "dates": [20250101, 20251231],
            "n": 128,
        },
        "validation": {
            "families": ["cancelled_count", "delivered_share"],
            "groups": {3},
            "dates": [20260101, 20260630],
            "n": 16,
        },
        "test": {
            "families": ["cancelled_value", "cancelled_share", "status_breakdown"],
            "groups": {4},
            "dates": [20260701, 20261123],
            "n": 24,
        },
    }
    manifests = {}
    all_ids = set()
    entities = {}
    templates = {}
    for split, config in parts.items():
        records = []
        entities[split] = set()
        templates[split] = set(config["families"])
        for restaurant in candidates:
            if entity_group(restaurant) not in config["groups"]:
                continue
            start, end = config["dates"]
            where = f"restaurant_id='{restaurant}' AND date_key BETWEEN {start} AND {end}"
            if c.execute("SELECT COUNT(*) FROM fact_order WHERE " + where).fetchone()[0] == 0:
                continue
            for family in config["families"]:
                question, expression = SCENARIOS[family]
                condition = where
                if family in ["count_delivered", "sum_delivered"]:
                    condition += " AND order_status='DELIVERED'"
                if family in ["cancelled_count", "cancelled_value"]:
                    condition += " AND order_status='CANCELLED'"
                sql = "SELECT " + expression + " FROM fact_order WHERE " + condition
                if family == "status_breakdown":
                    sql += " GROUP BY order_status ORDER BY order_status"
                expected = c.execute(sql).fetchall()
                if not expected or expected[0][0] is None:
                    continue
                q = f"Nhà hàng {restaurant}, từ {start} tới {end}: {question}."
                row_id = identity([split, family, restaurant, start, end])[:24]
                assert row_id not in all_ids
                all_ids.add(row_id)
                records.append(
                    {
                        "id": row_id,
                        "messages": [
                            {"role": "system", "content": SYSTEM},
                            {"role": "user", "content": q},
                        ],
                        "completion": sql + ";",
                        "reference_rows": expected,
                        "scenario": family,
                        "restaurant_id": restaurant,
                        "date_range": [start, end],
                        "label_source": "weak authored template; SQLite-executed reference; not independent human QA",
                    }
                )
                entities[split].add(restaurant)
                if len(records) >= config["n"]:
                    break
            if len(records) >= config["n"]:
                break
        assert len(records) == config["n"], "Insufficient supported examples; no fabricated rows"
        path = folder / (split + ".jsonl")
        body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records)
        if path.exists():
            assert path.read_text(encoding="utf-8") == body
        else:
            path.write_text(body, encoding="utf-8")
        manifests[split] = {
            "n": len(records),
            "file": str(path.relative_to(ROOT)),
            "sha256": sha(path),
            "membership_sha256": identity([r["id"] for r in records]),
            "scenarios": config["families"],
            "restaurant_ids_sha256": identity(sorted(entities[split])),
            "dates": config["dates"],
        }
    assert all(
        not entities[a] & entities[b] and not templates[a] & templates[b]
        for a, b in [("train", "validation"), ("train", "test"), ("validation", "test")]
    )
    manifest = {
        "dataset": "sql_weak_v1",
        "supervision": "WEAK_SYNTHETIC_VERIFIED_SQL_NOT_HUMAN_QA",
        "source_csv_sha256": sha(source),
        "source_csv_snapshot": "accepted canonical export 2026-11-22, not fresh live database",
        "reference_engine": "SQLite experimental proxy, not production PostgreSQL",
        "source_order_rows": c.execute("SELECT COUNT(*) FROM fact_order").fetchone()[0],
        "splits": manifests,
        "split_method": "disjoint authored scenario families + disjoint restaurant hash groups + temporal holdout",
        "privacy": "No raw reviews, customer data or source order IDs in SFT examples; no datasets uploaded to W&B",
        "limitations": [
            "Operators/business domain are related despite disjoint template IDs; not an independent human generalization benchmark",
            "No direct claim about production PostgreSQL/fallback correctness",
            "Limited SQL-only adaptation; no memorization of raw reviews",
            "Locked historical 50-case regression remains separate",
        ],
        "source_labels_generated_by_evaluated_model": False,
    }
    write(ROOT / "experiments/datasets/manifests/sql_weak_v1.json", manifest, immutable=True)
    c.close()
    print(
        json.dumps(
            {
                "dataset": manifest["dataset"],
                "source_rows": manifest["source_order_rows"],
                "splits": {s: m["n"] for s, m in manifests.items()},
                "supervision": manifest["supervision"],
            }
        )
    )


if __name__ == "__main__":
    main()

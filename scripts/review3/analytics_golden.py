"""Independent Python oracle and controlled SQLite analytics fixtures, never live data."""

import sqlite3
from collections import defaultdict, namedtuple
from contextlib import nullcontext
from datetime import date

import sqlglot
from sqlglot import exp

CATALOG = [
    {"restaurant_id": "1803", "restaurant_name": "AZ Tea - Fixture", "is_live_demo": True},
    {"restaurant_id": "145", "restaurant_name": "Beta Cafe", "is_live_demo": False},
    {"restaurant_id": "2642", "restaurant_name": "Gamma Cafe", "is_live_demo": False},
]
ORDERS = [("1803", "2026-01-02", 100, "DELIVERED"), ("1803", "2026-01-03", 200, "DELIVERED"),
          ("1803", "2026-01-04", 900, "PENDING"), ("1803", "2026-02-01", 400, "DELIVERED"),
          ("1803", "2026-03-01", 50, "DELIVERED"), ("145", "2026-01-01", 500, "DELIVERED"),
          ("145", "2026-02-01", 25, "DELIVERED"), ("2642", "2026-03-01", 600, "DELIVERED"),
          ("1803", "2026-12-31", 700, "DELIVERED")]
REVIEWS = [("1803", "2026-01-05", s, True) for s in ["POSITIVE"] * 3 + ["NEGATIVE", "NEUTRAL"]]
REVIEWS += [("1803", "2026-02-02", s, True) for s in ["POSITIVE"] + ["NEGATIVE"] * 3]
REVIEWS += [("145", "2026-01-04", s, True) for s in ["POSITIVE", "NEGATIVE"]]
REVIEWS += [("145", "2026-03-02", "NEUTRAL", True)] * 2
REVIEWS += [("1803", "2026-03-03", "POSITIVE", False)]


def cases():
    groups = [
        (["top 5 tháng có doanh thu cao nhất", "5 tháng có doanh thu cao nhất", "top 3 tháng doanh thu cao nhất", "top 1 tháng có doanh thu cao nhất", "top 2 tháng doanh thu cao nhất"], "month", "delivered_revenue", [], True),
        (["5 tháng có doanh thu cao nhất của AZ tea", "top 3 tháng doanh thu cao nhất AZ Tea", "top 2 tháng có doanh thu cao nhất AZ Tea", "top 1 tháng doanh thu cao nhất của AZ tea", "top 5 tháng doanh thu cao nhất nhà hàng 1803"], "month", "delivered_revenue", ["1803"], True),
        (["top 5 cửa hàng có doanh thu cao nhất", "5 cửa hàng doanh thu cao nhất", "top 3 nhà hàng doanh thu cao nhất", "top 2 chi nhánh doanh thu cao nhất", "top 1 nhà hàng có doanh thu cao nhất"], "restaurant", "delivered_revenue", [], True),
        (["tháng có review tích cực nhiều nhất có doanh thu là bao nhiêu", "tháng nào có nhiều review tích cực nhất và doanh thu", "top 2 tháng có doanh thu và nhiều review tích cực nhất", "top 3 tháng review tích cực nhiều nhất và doanh thu", "top 5 tháng có doanh thu và nhiều review tích cực nhất"], "month", "sales_positive_reviews", [], True),
        (["tháng có review tiêu cực nhiều nhất có doanh thu là bao nhiêu", "tháng nào có nhiều review tiêu cực nhất và doanh thu", "top 2 tháng có doanh thu và nhiều review tiêu cực nhất", "top 3 tháng review tiêu cực nhiều nhất và doanh thu", "top 5 tháng có doanh thu và nhiều review tiêu cực nhất"], "month", "sales_negative_reviews", [], True),
        (["doanh thu từng tháng của AZ Tea", "doanh thu theo tháng AZ tea", "doanh thu mỗi tháng AZ Tea", "monthly revenue AZ Tea", "doanh thu từng tháng nhà hàng 1803"], "month", "delivered_revenue", ["1803"], False),
        (["so sánh doanh thu và số review tích cực theo tháng", "doanh thu và đánh giá tích cực từng tháng", "doanh thu và số review tích cực mỗi tháng", "doanh thu và review tích cực monthly", "so sánh doanh thu và review tích cực theo tháng toàn hệ thống"], "month", "sales_positive_reviews", [], False),
        (["doanh thu và review trung lập theo tháng", "so sánh doanh thu và số review trung lập từng tháng", "doanh thu và review trung lập monthly", "doanh thu và số review trung lập mỗi tháng", "doanh thu và review trung lập theo tháng toàn hệ thống"], "month", "sales_neutral_reviews", [], False),
    ]
    result = []
    for questions, dimension, metric, ids, ranking in groups:
        for question in questions:
            import re
            n = re.search(r"(?:top\s*)?(\d+)\s+(?:tháng|cửa hàng|nhà hàng|chi nhánh)", question)
            limit = int(n[1]) if n else 1 if ranking else 36
            result.append({"id": f"G{len(result)+1:02}", "question": question, "dimension": dimension,
                           "metric": metric, "ids": ids, "ranking": ranking, "limit": limit,
                           "start": "2026-01-01", "end": "2026-03-31"})
    for first,last in [('2026-01-01','2026-01-31'),('2026-02-01','2026-02-28'),('2026-03-01','2026-03-31'),('2024-01-01','2024-12-31'),('2026-01-01','2026-02-28'),('2026-12-01','2026-12-31')]:
        result.append({**result[0], 'id':f'G{len(result)+1:02}', 'start':first,'end':last})
    return result


def oracle(case):
    """Aggregate Python tuples independently; never call production SQL/planner."""
    sales, counts, eligible = defaultdict(float), defaultdict(int), defaultdict(int)
    names = {r['restaurant_id']: r['restaurant_name'] for r in CATALOG}
    def key(rid, day):
        return day[:7] + '-01' if case['dimension'] == 'month' else rid
    def include(rid, day):
        return (not case['ids'] or rid in case['ids']) and case['start'] <= day <= case['end']
    for rid, day, amount, status in ORDERS:
        if include(rid, day):
            sales[key(rid, day)] += amount if status == 'DELIVERED' else 0
    cross = case['metric'].startswith('sales_')
    polarity = case['metric'].split('_')[1].upper() if cross else None
    if cross:
        for rid, day, sentiment, valid in REVIEWS:
            if include(rid, day):
                k = key(rid, day)
                eligible[k] += int(valid)
                counts[k] += int(valid and sentiment == polarity)
    rows = []
    for k in set(sales) | (set(counts) if cross else set()):
        row = {('period' if case['dimension']=='month' else 'restaurant_id'): k, 'delivered_revenue': sales.get(k)}
        if case['dimension'] == 'restaurant':
            row['restaurant_name'] = names[k]
        if cross:
            count = polarity.lower() + '_review_count'
            row[count] = counts.get(k)
            row[count+'_rate'] = counts[k]/eligible[k] if eligible.get(k) else None
        rows.append(row)
    count = polarity.lower() + '_review_count' if cross else 'delivered_revenue'
    if case['ranking']:
        rows.sort(key=lambda r: (r[count] is None, -(r[count] or 0), r.get('period', r.get('restaurant_id'))))
    else:
        rows.sort(key=lambda r:r['period'])
    return rows[:case['limit']]


def seed(db):
    """Only callers' disposable SQLite connection, no paths or production connections."""
    db.execute('CREATE TABLE orders(order_id TEXT,restaurant_id TEXT,restaurant_name TEXT,order_date TEXT,order_status TEXT,total_amount REAL,sales_amount REAL,updated_at TEXT,loaded_at TEXT)')
    db.execute('CREATE TABLE reviews(review_id TEXT,restaurant_id TEXT,restaurant_name TEXT,review_date TEXT,overall_sentiment TEXT,is_valid_sentiment BOOLEAN,created_at TEXT,loaded_at TEXT)')
    db.execute('CREATE TABLE dim_sales_restaurant(restaurant_id TEXT,restaurant_name TEXT,is_live_demo BOOLEAN)')
    db.executemany('INSERT INTO dim_sales_restaurant VALUES(?,?,?)',[(r['restaurant_id'],r['restaurant_name'],r['is_live_demo']) for r in CATALOG])
    names = {r['restaurant_id']:r['restaurant_name'] for r in CATALOG}
    for i,(rid,day,amount,status) in enumerate(ORDERS):
        db.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?)',(str(i),rid,names[rid],day,status,amount,amount,'2026-11-28','2026-11-28'))
    for i,(rid,day,sentiment,valid) in enumerate(REVIEWS):
        db.execute('INSERT INTO reviews VALUES(?,?,?,?,?,?,?,?)',(str(i),rid,names[rid],day,sentiment,valid,'2026-11-28','2026-11-28'))
    db.commit()


TODAY = date(2026, 11, 29)


class FixtureConnection:
    def __init__(self):
        self.db = sqlite3.connect(':memory:')
        self.db.create_function('MONTH_START', 1, lambda x:x[:7]+'-01')
        seed(self.db)

    def transaction(self, **kwargs):
        return nullcontext()

    def cursor(self):
        connection = self
        class Cursor:
            def execute(self, statement):
                tree = sqlglot.parse_one(statement, read='postgres')
                tree = tree.transform(lambda n: exp.Anonymous(this='MONTH_START', expressions=[n.this]) if isinstance(n,(exp.DateTrunc,exp.TimestampTrunc)) else n)
                self.cursor = connection.db.execute(tree.sql(dialect='sqlite'))
                Column = namedtuple('Column','name')
                self.description = [Column(c[0]) for c in self.cursor.description]
                return self
            def fetchmany(self,n):
                return self.cursor.fetchmany(n)
            def fetchall(self):
                return self.cursor.fetchall()
            def fetchone(self):
                return self.cursor.fetchone()
            def close(self):
                self.cursor.close()
        return Cursor()

    def execute(self, statement):
        return self.cursor().execute(statement)

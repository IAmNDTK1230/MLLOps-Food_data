"""General metric algebra / safety / schema transport / sync diagnosis, no live writes."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.review3.evaluate_dynamic_sql import (
    CAT,
    TABLES,
    Fixture,
    equivalent,
    load_tasks,
    oracle,
)
from src.ordering.sync_status import configuration_issues, describe_order
from src.sales.general_service import enabled, question_consistency
from src.sales.general_sql import (
    Proposal,
    SemanticPlan,
    SQLModel,
    compile_metrics,
    validate_proposal,
)


def test_frozen_task_integrity():
    path=Path('reports/analytics_generalization/frozen_tasks.json')
    assert hashlib.sha256(path.read_bytes()).hexdigest()=='3e2815e7430d6ca27dcdad69534fcb4fc3dd4c4bb30b39a2839a7ed758d360ee'
    data=load_tasks()
    assert hashlib.sha256(Path('reports/analytics_generalization/heldout_addendum.json').read_bytes()).hexdigest()=='d687999f9cb9d3fe1445238ba609ed05f16023a97b2ed0bd99d7c00be1b06a17'
    assert (len(data['development']),len(data['held_out']))==(40,60)
    assert not {c['question'] for c in data['development']} & {c['question'] for c in data['held_out']}


def test_development_metric_algebra_not_question_templates():
    data=json.loads(Path('reports/analytics_generalization/frozen_tasks.json').read_bytes())
    fixture=Fixture()
    try:
        for case in data['development']:
            if case['expected']['mode']!='DYNAMIC_QWEN_SQL':
                continue
            plan=SemanticPlan.model_validate(case['expected'])
            assert equivalent(fixture.execute(compile_metrics(plan,TABLES)),oracle(case['expected']))
    finally:
        fixture.db.close()


def test_general_sql_safety_and_join_contract():
    p=SemanticPlan(metrics=['delivered_revenue','positive_review_count'],dimensions=['restaurant_id','period'],grain='month')
    context={'start':p.start,'end':p.end,'restaurant_ids':[]}
    sql=compile_metrics(p,TABLES)
    validate_proposal(Proposal(plan=p,sql=sql),context,CAT,TABLES)
    bad="SELECT o.restaurant_id,DATE_TRUNC('MONTH',o.order_date) AS period,SUM(o.total_amount) AS delivered_revenue,COUNT(*) AS positive_review_count FROM FOODY.STAGING.STG_ORDERS o JOIN FOODY.STAGING.STG_REVIEWS r ON o.restaurant_id=r.restaurant_id WHERE o.order_date>=DATE '2026-01-01' AND o.order_date<=DATE '2026-03-31' GROUP BY o.restaurant_id,period LIMIT 100"
    with pytest.raises(ValueError,match='raw_cross_source_join'):
        validate_proposal(Proposal(plan=p,sql=bad),context,CAT,TABLES)
    with pytest.raises(ValueError):
        validate_proposal(Proposal(plan=p,sql='DELETE FROM FOODY.STAGING.STG_ORDERS'),context,CAT,TABLES)


def test_question_intent_is_not_verified_by_result_equality():
    p=SemanticPlan(metrics=['delivered_revenue'],dimensions=['restaurant_id','period'],grain='month')
    with pytest.raises(ValueError,match='unrequested_aggregation_grain'):
        question_consistency('Tính doanh thu giao thành công toàn hệ thống',p)
    with pytest.raises(ValueError,match='explicit_metric_mismatch'):
        question_consistency('số đánh giá tích cực theo tháng',p)
    assert enabled() is False


def test_schema_transport_nested_and_truncation(monkeypatch):
    client=SQLModel('http://fixture')
    requests=[]
    class Session:
        def post(self,url,**kwargs):
            requests.append(kwargs['json'])
            return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'choices':[{'message':{'content':'{}'},'finish_reason':'length'}]})
        def close(self):
            pass
    client.session.close()
    client.session=Session()
    with pytest.raises(ValueError,match='truncated_generation'):
        client.generate('system','question')
    assert requests[0]['response_format']['json_schema']['strict'] is True
    assert requests[0]['response_format']['json_schema']['schema']==Proposal.model_json_schema()


@pytest.mark.parametrize('published,attempts,error,receipt,expected',[
    (None,0,None,None,'WAITING_FOR_PUBLISHER'),
    (None,2,'AccessDenied',None,'PUBLICATION_FAILED'),
    ('2026-11-29',1,None,None,'INGESTION_OR_MART_PENDING'),
    ('2026-11-29',1,None,'SYNCED','PIPELINE_RECEIPTS_PRESENT')])
def test_sync_diagnosis_is_readonly_and_receipts_not_cloud_acceptance(published,attempts,error,receipt,expected):
    now=datetime.now(UTC)
    calls=[]
    class Conn:
        def execute(self,sql,args):
            calls.append(sql)
            assert sql.lstrip().upper().startswith('SELECT')
            if 'FROM fact_order' in sql:
                return SimpleNamespace(fetchone=lambda:('fixture','1803','DELIVERED',now,now))
            return SimpleNamespace(fetchall=lambda:[('event',80,'ORDER_DELIVERED',now,published,attempts,error,'key' if published else None,receipt,now if receipt else None)])
    result=describe_order(Conn(),'fixture')
    assert result['sync_state']==expected
    assert result['cloud_acceptance'].startswith('NOT_QUERIED')
    assert len(calls)==2


def test_scope_flags_fail_closed_diagnostic():
    assert 'SCOPED_SALES_REQUIRES_SCOPED_REVIEW_ORCHESTRATION' in configuration_issues({'FOODY_PUBLIC_SALES_AUTO_SYNC':'true'})
    assert configuration_issues({'FOODY_LIVE_EVENT_SYNC_ENABLED':'true','FOODY_PUBLIC_SALES_AUTO_SYNC':'true','FOODY_PUBLIC_REVIEW_AUTO_SYNC':'true'})==[]

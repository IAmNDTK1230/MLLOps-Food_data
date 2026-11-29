"""Controlled SQLite SQL/result and UI/auth regressions; no live queries or model calls."""

import json
from contextlib import contextmanager

import pytest

from scripts.review3.analytics_golden import CATALOG, TODAY, FixtureConnection, cases, oracle
from src.sales import cross_sql
from src.sales.cross_router import route_cross


class RejectedModel:
    def generate(self, **kwargs):
        raise ValueError('fixture model rejection')


@pytest.fixture
def fixture_source(monkeypatch):
    conn = FixtureConnection()
    @contextmanager
    def connection(backend):
        yield conn,'postgres',{'orders':'orders','reviews':'reviews'}
    monkeypatch.setattr(cross_sql,'analytical_connection',connection)
    monkeypatch.setenv('FOODY_CROSS_ANALYTICS_BACKEND','postgres')
    @contextmanager
    def rejected():
        yield RejectedModel()
    yield conn,rejected
    conn.db.close()


@pytest.mark.parametrize('case',cases(),ids=lambda c:c['id'])
def test_golden_real_fallback_sql_vs_independent_python(case,fixture_source):
    _,gateway = fixture_source
    plan = route_cross(case['question'],CATALOG,start=case['start'],end=case['end'],today=TODAY)
    assert (plan.metric,plan.dimension,plan.restaurant_ids,plan.limit)==(case['metric'],case['dimension'],case['ids'],case['limit'])
    result = cross_sql._answer_sql(case['question'],plan,'postgres',gateway)
    assert cross_sql.same_results(result['rows'],oracle(case))
    assert result['sql_details']['execution_mode']=='VERIFIED_ANALYTICS_FALLBACK'
    assert result['data_freshness']['future_business_date_warning']


def test_month_grain_and_polarity_enforced_even_empty():
    plan=route_cross('top 5 tháng doanh thu cao nhất',[],today=TODAY)
    with pytest.raises(ValueError,match='aggregation_grain'):
        cross_sql.verify_scope('SELECT SUM(total_amount) AS delivered_revenue FROM orders WHERE order_date>=DATE\'2026-01-01\' AND order_date<=DATE\'2026-11-29\' LIMIT 5',plan,'postgres',{'orders':'orders','reviews':'reviews'})


def test_generated_draft_path_against_independent_oracle(fixture_source):
    _,_gateway=fixture_source
    case=cases()[0]
    plan=route_cross(case['question'],CATALOG,start=case['start'],end=case['end'],today=TODAY)
    # Hand-authored alternate SQL, not the production reference_query.
    statement="""SELECT DATE_TRUNC('MONTH',order_date) AS period,
        SUM(CASE WHEN UPPER(order_status)='DELIVERED' THEN COALESCE(total_amount,sales_amount) ELSE 0 END) AS delivered_revenue
        FROM orders WHERE order_date>=DATE '2026-01-01' AND order_date<=DATE '2026-03-31'
        GROUP BY DATE_TRUNC('MONTH',order_date) ORDER BY delivered_revenue DESC NULLS LAST,period LIMIT 5"""
    class Draft:
        def generate(self,**kwargs):
            return {'sql':statement},{'latency_ms':1}
    @contextmanager
    def gateway():
        yield Draft()
    result=cross_sql._answer_sql(case['question'],plan,'postgres',gateway)
    assert result['sql_details']['execution_mode']=='QWEN_TEXT_TO_SQL'
    assert cross_sql.same_results(result['rows'],oracle(case))


def test_polarity_substitution_rejected():
    plan=route_cross('số review tích cực theo tháng',CATALOG,start='2026-01-01',end='2026-03-31',today=TODAY)
    with pytest.raises(ValueError,match='sentiment_definition'):
        cross_sql.verify_scope("SELECT DATE_TRUNC('MONTH',review_date) AS period,SUM(CASE WHEN is_valid_sentiment AND UPPER(overall_sentiment)='NEGATIVE' THEN 1 ELSE 0 END) AS positive_review_count FROM reviews GROUP BY DATE_TRUNC('MONTH',review_date)",plan,'postgres',{'orders':'orders','reviews':'reviews'})


def test_readonly_sql_policy():
    from src.security.analytical_sql import validate_analytical_sql
    for sql in ['DELETE FROM orders','DROP TABLE reviews','SELECT 1; DELETE FROM orders']:
        with pytest.raises(ValueError):
            validate_analytical_sql(sql,{'orders':cross_sql.ORDER_COLUMNS})


def test_ambiguous_entity_rejected():
    cat=[{**CATALOG[0],'restaurant_id':str(i)} for i in [1,2]]
    with pytest.raises(ValueError,match='nhiều chi nhánh'):
        route_cross('doanh thu từng tháng AZ Tea',cat,today=TODAY)


def test_date_filters_no_broadening_and_empty(fixture_source):
    _,gateway=fixture_source
    plan=route_cross('top 5 tháng có doanh thu cao nhất',CATALOG,start='2024-01-01',end='2024-12-31',today=TODAY)
    result=cross_sql._answer_sql('q',plan,'postgres',gateway)
    assert result['rows']==[] and result['sql_details']['empty_result']=='NO_MATCHING_REFERENCE_ROWS'
    clipped=route_cross('doanh thu từng tháng năm 2026',CATALOG,start='2026-02-10',end='2026-03-20',today=TODAY)
    assert (clipped.start_date,clipped.end_date)==('2026-02-10','2026-03-20')
    with pytest.raises(ValueError,match='bộ lọc'):
        route_cross('doanh thu từng tháng năm 2025',CATALOG,start='2026-01-01',end='2026-03-31',today=TODAY)


def test_new_sales_and_cross_entrypoints_preserve_month(fixture_source,monkeypatch):
    from src.sales import service
    from src.sales.cross_chat import analyze_chat
    conn,gateway=fixture_source
    original=cross_sql.answer_sql
    monkeypatch.setattr(cross_sql,'answer_sql',lambda q,p,*args: original(q,p,gateway))
    q='doanh thu từng tháng của AZ Tea'
    sales=service.answer_question(conn,'1803',q,today=TODAY,start_date='2026-01-01',end_date='2026-03-31')
    cross=analyze_chat(conn,q,selected_id='1803',start='2026-01-01',end='2026-03-31',gateway_factory=gateway)
    assert [r['delivered_revenue'] for r in sales['display_rows']]==[300,400,50]
    assert [r['delivered_revenue'] for r in cross['analysis']['supporting_metrics']]==[300,400,50]
    assert sales['request_id']!=cross['request_id']
    from src.sales.trace import lookup
    assert lookup(sales['request_id'])['sql_path']=='VERIFIED_ANALYTICS_FALLBACK'
    assert lookup(sales['request_id'])['failed_stages']==['sql_generation','sql_generation']
    assert 'E03' in lookup(sales['request_id'])['error_codes']
    assert lookup(cross['request_id'])['normalized_intent']['dimension']=='month'


def test_trace_redaction_and_retention(tmp_path,monkeypatch):
    from src.sales.trace import lookup, traced
    monkeypatch.setenv('FOODY_ANALYTICS_TRACE_PATH',str(tmp_path/'trace.db'))
    @traced('fixture')
    def run(question):
        return {'status':'ok','sql_details':{'sql':"SELECT 'private@example.com' AS value",'parameters':{'secret':'never-store-this'}}}
    result=run('private@example.com password=never-store-this')
    trace=lookup(result['request_id'])
    encoded=json.dumps(trace)
    assert 'private@example.com' not in encoded and 'never-store-this' not in encoded
    assert trace['semantic_validation']=='NOT_REPORTED'


def test_activation_auth_and_trace_api(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import api
    monkeypatch.setenv('FOODY_PUBLIC_ORDERING_DEMO','true')
    monkeypatch.setenv('FOODY_PUBLIC_ORDERING_CODE','fixture-invitation-code-123')
    monkeypatch.setenv('FOODY_ORDERING_OPERATOR_TOKEN','fixture-operator-token-12345678901234567890')
    client=TestClient(api)
    for headers in [{},{'X-Foody-Demo-Code':'wrong'}]:
        assert client.get('/ordering/invitation',headers=headers).status_code==403
    assert client.get('/ordering/invitation',headers={'X-Foody-Demo-Code':'fixture-invitation-code-123'}).json()=={'authorized':True}
    assert client.get('/analytics/traces/'+'a'*32).status_code==403


def test_missing_semantic_status_is_not_badged_verified():
    from src.ui.sales_view import sql_presentation
    _,_,badges,_=sql_presentation({'status':'ok','execution_mode':'QWEN_TEXT_TO_SQL','sql_details':{'sql':'SELECT 1'}})
    assert not any(label=='Verified' for label,_ in badges)
    assert any('NOT_REPORTED' in label for label,_ in badges)


def test_trace_failure_stages(tmp_path,monkeypatch):
    from src.sales.trace import AnalyticsFailure, lookup, traced
    monkeypatch.setenv('FOODY_ANALYTICS_TRACE_PATH',str(tmp_path/'trace.db'))
    @traced('fixture')
    def run(question):
        raise AnalyticsFailure('E05','safe unavailable message')
    with pytest.raises(AnalyticsFailure):
        run('private question not persisted')
    import sqlite3
    with sqlite3.connect(tmp_path/'trace.db') as db:
        identifier=db.execute('SELECT id FROM traces').fetchone()[0]
    trace=lookup(identifier)
    assert trace['error_codes']==['E05'] and trace['final_status']=='error'


def test_ordering_normal_cart_has_no_invitation_field(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app import ordering
    monkeypatch.setenv('FOODY_PUBLIC_ORDERING_DEMO','true')
    app=AppTest.from_string("from app.ordering import _cart_view\nimport streamlit as st\nst.session_state['ordering_cart']={}\n_cart_view('1803')").run()
    assert not app.exception
    assert not any(w.label=='Mã mời demo' for w in app.text_input)
    assert 'Mã mời demo' not in __import__('inspect').getsource(ordering._cart_view)


@pytest.mark.parametrize('dark',[False,True])
def test_warning_contrast(dark):
    import re

    from src.ui.ordering_styles import theme_css
    css=theme_css(dark)
    colors=[re.search('--foody-warning-'+name+':(#[0-9a-f]{6})',css)[1] for name in ['bg','text']]
    def luminance(c):
        rgb=[int(c[i:i+2],16)/255 for i in [1,3,5]]
        return sum(a*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for a,x in zip([.2126,.7152,.0722],rgb,strict=True))
    a,b=sorted(map(luminance,colors))
    assert (b+.05)/(a+.05)>=4.5

"""Opt-in compositional SQL: model proposes plan+SQL; a metric algebra verifies it.

No per-question SQL templates, prompts or held-out examples. Legacy routes remain
unchanged unless explicitly enabled. The metric compiler is a transparent oracle,
never presented to the model as its generated SQL.
"""

import json
from datetime import date
from typing import Literal

import requests
import sqlglot
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlglot import exp

from src.sales.semantic_plan import plain
from src.security.analytical_sql import validate_analytical_sql

DELIVERED = "UPPER(order_status)='DELIVERED'"
VALID = "is_valid_sentiment"
METRICS = {
    'delivered_revenue': ('orders', f"SUM(CASE WHEN {DELIVERED} THEN COALESCE(total_amount,sales_amount) ELSE 0 END)", 'VND, delivered only'),
    'delivered_orders': ('orders', f"SUM(CASE WHEN {DELIVERED} THEN 1 ELSE 0 END)", 'count, delivered only'),
    'average_order_value': ('orders', f"SUM(CASE WHEN {DELIVERED} THEN COALESCE(total_amount,sales_amount) ELSE 0 END)/NULLIF(SUM(CASE WHEN {DELIVERED} THEN 1 ELSE 0 END),0)", 'VND per delivered order; ratio of totals'),
    'cancellation_rate': ('orders', "SUM(CASE WHEN UPPER(order_status)='CANCELLED' THEN 1 ELSE 0 END)*1.0/NULLIF(COUNT(*),0)", 'cancelled / all orders, fraction'),
    'review_count': ('reviews', 'COUNT(*)', 'all observed reviews'),
    **{p.lower()+'_review_count': ('reviews',f"SUM(CASE WHEN {VALID} AND UPPER(overall_sentiment)='{p}' THEN 1 ELSE 0 END)",'count, valid inferred sentiment only') for p in ['POSITIVE','NEGATIVE','NEUTRAL']},
}
COLUMNS = {'orders': {'order_id':'TEXT unique','restaurant_id':'TEXT','restaurant_name':'TEXT','order_date':'DATE','order_status':'TEXT','total_amount':'NUMBER','sales_amount':'NUMBER'},
           'reviews': {'review_id':'TEXT unique','restaurant_id':'TEXT','restaurant_name':'TEXT','review_date':'DATE','overall_sentiment':'TEXT POSITIVE NEGATIVE NEUTRAL','is_valid_sentiment':'BOOLEAN'}}


class SemanticPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['DYNAMIC_QWEN_SQL','CLARIFICATION_REQUIRED','INSUFFICIENT_DATA'] = 'DYNAMIC_QWEN_SQL'
    metrics: list[Literal['delivered_revenue','delivered_orders','average_order_value','cancellation_rate','review_count','positive_review_count','negative_review_count','neutral_review_count']] = Field(default_factory=list,max_length=5)
    dimensions: list[Literal['restaurant_id','period']] = Field(default_factory=list,max_length=2)
    grain: Literal['day','week','month'] | None = None
    restaurant_ids: list[str] = Field(default_factory=list,max_length=20)
    start: str = '2026-01-01'
    end: str = '2026-03-31'
    limit: int = Field(default=100,ge=1,le=100,strict=True)
    sort: str | None = None

    @model_validator(mode='after')
    def valid(self):
        if self.mode != 'DYNAMIC_QWEN_SQL':
            return self
        if not self.metrics or not set(self.metrics)<=METRICS.keys() or len(set(self.metrics))!=len(self.metrics):
            raise ValueError('unsupported_metric')
        if len(set(self.dimensions))!=len(self.dimensions) or ('period' in self.dimensions)!=(self.grain is not None):
            raise ValueError('aggregation_grain')
        if date.fromisoformat(self.start)>date.fromisoformat(self.end):
            raise ValueError('date_scope')
        if self.sort is not None and self.sort not in self.metrics:
            raise ValueError('ranking_metric')
        return self


class Proposal(BaseModel):
    model_config = ConfigDict(extra='forbid')
    plan: SemanticPlan
    sql: str = Field(default='',max_length=6000)


def semantic_hints(question):
    """Business-concept vocabulary, not question/SQL pairs; unknown wording stays unasserted."""
    q=plain(question)
    aliases={'delivered_revenue':['doanh thu','revenue'], 'delivered_orders':['so don','delivered orders'],
             'average_order_value':['gia tri trung binh','aov','average order value'], 'cancellation_rate':['ty le huy','cancellation rate'],
             'positive_review_count':['danh gia tich cuc','review tich cuc','positive review'],
             'negative_review_count':['danh gia tieu cuc','review tieu cuc','negative review'],
             'neutral_review_count':['danh gia trung lap','review trung lap','neutral review']}
    measures=[metric for metric,terms in aliases.items() if any(term in q for term in terms)]
    if not any('review_count' in m for m in measures) and ('so danh gia' in q or 'so review' in q):
        measures.append('review_count')
    dims=[]
    grain=None
    for unit,terms in [('month',['theo thang','tung thang','monthly']),('week',['theo tuan','tung tuan','weekly']),('day',['theo ngay','tung ngay','daily'])]:
        if any(term in q for term in terms):
            grain=unit
    if any(term in q for term in ['theo nha hang','tung nha hang','by restaurant']):
        dims.append('restaurant_id')
    if grain:
        dims.append('period')
    return {'metrics':measures,'dimensions':dims,'grain':grain}


def grounded_prompt(question, context, catalog, tables):
    hints=semantic_hints(question)
    candidates=hints['metrics'] or list(METRICS)
    sources={METRICS[m][0] for m in candidates}
    schema={tables[k]:v for k,v in COLUMNS.items() if k in sources}
    system=("Return JSON plan and read-only Snowflake SELECT sql. No explanations. "
            "Infer requested measures and dimensions from the QUESTION, not the list of available metrics. Do not add unrequested measures or grouping. Scalar totals have dimensions [] and grain null. "
            "Use only schema/metrics. Business dates, not ingestion dates. "
            "For sales+reviews aggregate EACH table at requested dimensions BEFORE joining; never raw orders JOIN raw reviews. "
            "period is DATE_TRUNC('MONTH'|'WEEK'|'DAY',business_date); restaurant_id is TEXT. "
            "Select aliases exactly dimensions + metrics; restaurant_name optional. "
            "Use context date bounds inclusive and context restaurant IDs; empty IDs means global. "
            "Order by dimensions ascending unless ranking requested, then metric DESC,tie dimensions ASC. LIMIT plan.limit. "
            "Missing costs/profit or unsupported calculation: INSUFFICIENT_DATA,sql empty. Ambiguous branch: CLARIFICATION_REQUIRED,sql empty. "
            "No scope broadening. No tools or writes.")
    user=json.dumps({'question':question,'context':context,'entities':catalog,'schema':schema,
                     'semantic_hints_from_business_vocabulary':hints,
                     'metrics':{k:{'source':METRICS[k][0],'definition':METRICS[k][1]} for k in candidates},
                     'plan_fields':{'metrics':'supported keys only','dimensions':{'allowed':['restaurant_id','period'],'scalar':[]},'grain':{'allowed':['day','week','month',None]},'restaurant_ids':'context scope','start':context['start'],'end':context['end'],'sort':'rank metric or null','limit':'100 unless top N'}},ensure_ascii=False)
    return system,user,schema


def check_plan(plan,context,catalog):
    known={str(r['restaurant_id']) for r in catalog}
    if not set(plan.restaurant_ids)<=known:
        raise ValueError('entity_resolution')
    if plan.mode=='DYNAMIC_QWEN_SQL' and (plan.restaurant_ids!=context['restaurant_ids'] or plan.start!=context['start'] or plan.end!=context['end']):
        raise ValueError('scope_change')


def compile_metrics(plan,tables):
    """Compositional algebra, not a natural-language question switch."""
    dims=plan.dimensions
    ctes=[]
    domains=list(dict.fromkeys(METRICS[m][0] for m in plan.metrics))
    for domain in domains:
        day='order_date' if domain=='orders' else 'review_date'
        expressions=[]
        groups=[]
        for dim in dims:
            expression="restaurant_id" if dim=='restaurant_id' else f"DATE_TRUNC('{plan.grain}',{day})"
            expressions.append(expression+' AS '+dim)
            groups.append(expression)
        expressions += [METRICS[m][1]+' AS '+m for m in plan.metrics if METRICS[m][0]==domain]
        ids=''
        if plan.restaurant_ids:
            # IDs are resolved against trusted catalog, never arbitrary user literals.
            ids=' AND restaurant_id IN ('+','.join("'"+r.replace("'","''")+"'" for r in plan.restaurant_ids)+')'
        where=f"{day}>=DATE '{plan.start}' AND {day}<=DATE '{plan.end}'"+ids
        ctes.append(domain+'_agg AS (SELECT '+','.join(expressions)+' FROM '+tables[domain]+' WHERE '+where+(' GROUP BY '+','.join(groups) if groups else '')+')')
    if len(domains)==1:
        projection=','.join([*dims,*plan.metrics])
        source=domains[0]+'_agg'
    else:
        projection=','.join([f'COALESCE(orders_agg.{d},reviews_agg.{d}) AS {d}' for d in dims]+[METRICS[m][0]+'_agg.'+m+' AS '+m for m in plan.metrics])
        on=' AND '.join('orders_agg.'+d+'=reviews_agg.'+d for d in dims) or '1=1'
        source='orders_agg FULL OUTER JOIN reviews_agg ON '+on
    sort=([plan.sort+' DESC NULLS LAST'] if plan.sort else [])+dims
    return 'WITH '+','.join(ctes)+' SELECT '+projection+' FROM '+source+(' ORDER BY '+','.join(sort) if sort else '')+f' LIMIT {plan.limit}'


def validate_proposal(proposal,context,catalog,tables):
    plan=proposal.plan
    check_plan(plan,context,catalog)
    schema={tables[k]:v.keys() for k,v in COLUMNS.items()}
    sql,_=validate_analytical_sql(proposal.sql,schema,dialect='snowflake')
    tree=sqlglot.parse_one(sql,read='snowflake')
    if not set([*plan.dimensions,*plan.metrics])<=set(tree.named_selects):
        raise ValueError('result_columns')
    if int(tree.args['limit'].expression.this)!=plan.limit:
        raise ValueError('ranking_limit')
    if plan.grain:
        units=[getattr(n.args.get('unit'),'name','').lower() for n in tree.find_all(exp.DateTrunc,exp.TimestampTrunc)]
        if not units or any(u!=plan.grain for u in units):
            raise ValueError('aggregation_grain')
    for select in tree.find_all(exp.Select):
        bases=[t for t in select.find_all(exp.Table) if '.'.join(p.name for p in t.parts).lower() in {v.lower() for v in tables.values()} and t.find_ancestor(exp.Select) is select]
        if len(bases)>1:
            raise ValueError('raw_cross_source_join')
        if bases:
            where=select.args.get('where')
            if where is None or any(isinstance(n,(exp.Or,exp.Not)) for n in where.walk()):
                raise ValueError('scope_filter')
            literals={str(n.this) for n in where.find_all(exp.Literal)}
            if not {plan.start,plan.end,*plan.restaurant_ids}<=literals:
                raise ValueError('scope_filter')
    return sql


class SQLModel:
    """Existing local llama.cpp only, no launch, weights load or telemetry writes."""
    def __init__(self,url='http://127.0.0.1:8193'):
        self.url=url.rstrip('/')
        self.session=requests.Session()
        self.session.trust_env=False

    def generate(self,system,user):
        response=self.session.post(self.url+'/v1/chat/completions',json={'messages':[{'role':'system','content':system},{'role':'user','content':user}],
            'response_format':{'type':'json_schema','json_schema':{'name':'foody_analytics','strict':True,'schema':Proposal.model_json_schema()}},'temperature':0,'seed':42,'max_tokens':640,'cache_prompt':False,'stream':False},timeout=(3,45))
        response.raise_for_status()
        data=response.json()
        if data['choices'][0].get('finish_reason')=='length':
            raise ValueError('truncated_generation')
        return data['choices'][0]['message']['content'],data.get('usage',{})

    def close(self):
        self.session.close()

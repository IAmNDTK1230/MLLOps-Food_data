"""Frozen actual-Qwen evaluation on disposable fixtures; never queries live warehouses.

Full-hybrid results replay the EXACT captured model proposal, without a second
inference. This separates generation capability from fallback policy performance.
"""

import csv
import hashlib
import json
import math
import sqlite3
import statistics
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter, sleep

import requests
import sqlglot
from sqlglot import exp

from scripts.review3.analytics_golden import CATALOG, ORDERS, REVIEWS, seed
from src.sales.cross_sql import same_results
from src.sales.general_sql import (
    Proposal,
    SQLModel,
    check_plan,
    compile_metrics,
    grounded_prompt,
    validate_proposal,
)

ROOT = Path('reports/analytics_generalization')
TABLES = {'orders':'FOODY.STAGING.STG_ORDERS','reviews':'FOODY.STAGING.STG_REVIEWS'}
EXTRA = [('1803','2026-02-20',80,'CANCELLED'),('145','2026-02-25',20,'REFUNDED')]
CAT = [*CATALOG,{'restaurant_id':'1804','restaurant_name':'AZ Tea - Other Fixture','is_live_demo':True}]


def load_tasks():
    tasks=json.loads((ROOT/'frozen_tasks.json').read_bytes())
    addendum=ROOT/'heldout_addendum.json'
    if addendum.exists():
        patch=json.loads(addendum.read_bytes())
        assert hashlib.sha256((ROOT/'frozen_tasks.json').read_bytes()).hexdigest()==patch['original_frozen_sha256']
        tasks['held_out']=[r for r in tasks['held_out'] if r['id'] not in patch['excluded_ids']]+patch['replacement_cases']
    assert len(tasks['development'])==40 and len(tasks['held_out'])==60
    assert not {r['question'] for r in tasks['development']} & {r['question'] for r in tasks['held_out']}
    return tasks


def bucket(day,grain):
    value=date.fromisoformat(str(day)[:10])
    if grain=='month':
        return value.replace(day=1).isoformat()
    if grain=='week':
        return (value-timedelta(days=value.weekday())).isoformat()
    return value.isoformat()


def oracle(plan):
    """Independent tuple arithmetic, never production metric expressions/compiler."""
    sales,feedback=defaultdict(list),defaultdict(list)
    def key(rid,day):
        return tuple(rid if d=='restaurant_id' else bucket(day,plan['grain']) for d in plan['dimensions'])
    def include(rid,day):
        return (not plan['restaurant_ids'] or rid in plan['restaurant_ids']) and plan['start']<=day<=plan['end']
    for rid,day,value,status in [*ORDERS,*EXTRA]:
        if include(rid,day):
            sales[key(rid,day)].append((value,status))
    for rid,day,sentiment,valid in REVIEWS:
        if include(rid,day):
            feedback[key(rid,day)].append((sentiment,valid))
    sales_needed=any(m in {'delivered_revenue','delivered_orders','average_order_value','cancellation_rate'} for m in plan['metrics'])
    reviews_needed=any(m not in {'delivered_revenue','delivered_orders','average_order_value','cancellation_rate'} for m in plan['metrics'])
    keys=(set(sales) if sales_needed else set())|(set(feedback) if reviews_needed else set())
    if not plan['dimensions']:
        keys={()}
    result=[]
    for key_value in keys:
        row=dict(zip(plan['dimensions'],key_value,strict=True))
        orders=sales.get(key_value)
        reviews=feedback.get(key_value)
        for metric in plan['metrics']:
            if metric in {'delivered_revenue','delivered_orders','average_order_value','cancellation_rate'}:
                if not orders:
                    row[metric]=None
                    continue
                delivered=[amount for amount,status in orders if status=='DELIVERED']
                row[metric]={'delivered_revenue':sum(delivered),'delivered_orders':len(delivered),
                             'average_order_value':sum(delivered)/len(delivered) if delivered else None,
                             'cancellation_rate':sum(status=='CANCELLED' for _,status in orders)/len(orders)}[metric]
            else:
                row[metric]=None if reviews is None else len(reviews) if metric=='review_count' else sum(valid and sentiment==metric.split('_')[0].upper() for sentiment,valid in reviews)
        result.append(row)
    result.sort(key=lambda r:tuple(r[d] for d in plan['dimensions']))
    if plan.get('sort'):
        result.sort(key=lambda r:(r[plan['sort']] is None,-(r[plan['sort']] or 0)))
    return result[:plan['limit']]


class Fixture:
    def __init__(self):
        self.db=sqlite3.connect(':memory:')
        seed(self.db)
        for i,(rid,day,value,status) in enumerate(EXTRA):
            self.db.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?)',(f'extra{i}',rid,'Fixture',day,status,value,value,'2026-11-28','2026-11-28'))
        self.db.create_function('BUCKET',2,bucket)

    def execute(self,statement):
        tree=sqlglot.parse_one(statement,read='snowflake')
        def transform(node):
            if isinstance(node,exp.Table):
                name='.'.join(p.name for p in node.parts).upper()
                if name in TABLES.values():
                    return exp.Table(this=exp.to_identifier(next(k for k,v in TABLES.items() if v==name)),alias=node.args.get('alias'))
            if isinstance(node,(exp.DateTrunc,exp.TimestampTrunc)):
                return exp.Anonymous(this='BUCKET',expressions=[node.this,exp.Literal.string(node.args['unit'].name.lower())])
            return node
        sql=tree.transform(transform).sql(dialect='sqlite')
        c=self.db.execute(sql)
        names=[d[0].lower() for d in c.description]
        return [dict(zip(names,r,strict=True)) for r in c.fetchmany(101)]


def equivalent(actual,expected):
    if expected:
        actual=[{k:r.get(k) for k in expected[0]} for r in actual]
    return same_results(actual,expected)


def same_plan(actual,expected):
    keys=['mode'] if expected['mode']!='DYNAMIC_QWEN_SQL' else ['metrics','dimensions','grain','restaurant_ids','start','end','limit','sort']
    return all(actual.get(k)==expected.get(k) for k in keys)


def main():
    tasks_path=ROOT/'frozen_tasks.json'
    raw=tasks_path.read_bytes()
    tasks=load_tasks()
    sha=hashlib.sha256(raw).hexdigest()
    target=ROOT/'dynamic_results.jsonl'
    done={json.loads(x)['id'] for x in target.read_text('utf-8').splitlines()} if target.exists() else set()
    fixture=Fixture()
    model=SQLModel()
    manifest={'dataset_sha256':sha,'source_sha256':hashlib.sha256(Path('src/sales/general_sql.py').read_bytes()).hexdigest(),
              'pre_holdout_addendum_sha256':hashlib.sha256((ROOT/'heldout_addendum.json').read_bytes()).hexdigest(),
              'endpoint':'local existing Qwen:8193','temperature':0,'seed':42,'max_tokens':640,'timeout_seconds':45,'concurrency':1}
    manifest_path=ROOT/'evaluation_manifest.json'
    if manifest_path.exists() and json.loads(manifest_path.read_text())!=manifest:
        raise ValueError('Frozen evaluation configuration changed; create a separately reviewed protocol version')
    manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    failures=0
    try:
        for split in ['development','held_out']:
            for task in tasks[split]:
                if task['id'] in done:
                    continue
                start=perf_counter()
                stage='schema_grounding'
                row={'id':task['id'],'split':split,'dataset_sha256':sha,'question':task['question'],'expected_plan':task['expected'],'first_failure':None,'dynamic_correct':False,'verified_correct':None,'hybrid_correct':False}
                proposal=None
                try:
                    system,user,_=grounded_prompt(task['question'],task['context'],CAT,TABLES)
                    stage='sql_generation'
                    text,usage=model.generate(system,user)
                    row.update(raw_model_output=text,usage=usage)
                    proposal=Proposal.model_validate_json(text)
                    row['actual_plan']=proposal.plan.model_dump()
                    row['intent_correct']=same_plan(row['actual_plan'],task['expected'])
                    if proposal.plan.mode!='DYNAMIC_QWEN_SQL':
                        row['dynamic_correct']=row['intent_correct']
                        row['hybrid_correct']=row['intent_correct']
                    else:
                        stage='semantic_validation'
                        sql=validate_proposal(proposal,task['context'],CAT,TABLES)
                        row['syntax_valid']=True
                        stage='sql_execution'
                        actual=fixture.execute(sql)
                        row.update(actual_rows=actual,execution_success=True)
                        expected=oracle(task['expected']) if task['expected']['mode']=='DYNAMIC_QWEN_SQL' else []
                        row['expected_rows']=expected
                        row['result_equivalent']=equivalent(actual,expected)
                        row['dynamic_correct']=row['intent_correct'] and row['result_equivalent']
                        if not row['dynamic_correct']:
                            row['first_failure']='semantic_intent' if not row['intent_correct'] else 'result_equivalence'
                    failures=0
                except Exception as error:
                    row.update(first_failure=stage,error_category=type(error).__name__,reason=str(error)[:80] if isinstance(error,ValueError) else type(error).__name__)
                    if isinstance(error,requests.Timeout):
                        failures+=1
                    else:
                        failures=0
                # Verified-only uses independent task plan; it is NOT intent/NL accuracy.
                if task['expected']['mode']=='DYNAMIC_QWEN_SQL':
                    try:
                        from src.sales.general_sql import SemanticPlan
                        gold=SemanticPlan.model_validate(task['expected'])
                        row['verified_correct']=equivalent(fixture.execute(compile_metrics(gold,TABLES)),oracle(task['expected']))
                    except Exception as error:
                        row['verified_error']=type(error).__name__
                # Hybrid policy replay uses model's own validated plan, NEVER gold plan as fallback.
                if proposal and proposal.plan.mode=='DYNAMIC_QWEN_SQL':
                    try:
                        check_plan(proposal.plan,task['context'],CAT)
                        if row['dynamic_correct']:
                            row.update(hybrid_correct=True,hybrid_mode='DYNAMIC_QWEN_SQL')
                        else:
                            actual=fixture.execute(compile_metrics(proposal.plan,TABLES))
                            row.update(hybrid_correct=bool(row.get('intent_correct')) and equivalent(actual,oracle(task['expected'])),hybrid_mode='FALLBACK')
                    except Exception:
                        row['hybrid_mode']='INSUFFICIENT_DATA'
                row['seconds']=perf_counter()-start
                with target.open('a',encoding='utf-8') as f:
                    f.write(json.dumps(row,ensure_ascii=False,default=str)+'\n')
                print(json.dumps({'id':row['id'],'split':split,'dynamic_correct':row['dynamic_correct'],'first_failure':row['first_failure'],'seconds':round(row['seconds'],2)}),flush=True)
                if failures>=3:
                    print('STOPPED: three consecutive model timeouts; preserve shared service capacity',flush=True)
                    return 2
                sleep(.25)
    finally:
        model.close()
        fixture.db.close()
    return 0


def summarize():
    rows=[json.loads(x) for x in (ROOT/'dynamic_results.jsonl').read_text('utf-8').splitlines()]
    output={}
    for split,total in [('development',40),('held_out',60)]:
        selected=[r for r in rows if r['split']==split]
        times=sorted(r['seconds'] for r in selected)
        n=len(selected)
        output[split]={'executed':n,'frozen_total':total,'dynamic_correct':sum(r['dynamic_correct'] for r in selected),
                       'dynamic_accuracy_evaluated':sum(r['dynamic_correct'] for r in selected)/n if n else None,
                       'complete':n==total,'verified_correct':sum(r.get('verified_correct') is True for r in selected),
                       'verified_supported_denominator':sum(r['expected_plan']['mode']=='DYNAMIC_QWEN_SQL' for r in selected),
                       'hybrid_policy_replay_correct':sum(r['hybrid_correct'] for r in selected),
                       'p50_seconds':statistics.median(times) if n else None,'p95_seconds':times[math.ceil(.95*n)-1] if n else None}
    (ROOT/'summary.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    with Path('docs/review3/CROSS_AI_FAILURE_CASES.csv').open('w',encoding='utf-8',newline='') as f:
        fields=['id','split','question','first_failure','error_category','reason','dynamic_correct','hybrid_correct','seconds']
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(r for r in rows if not r['dynamic_correct'])
    print(json.dumps(output))


if __name__=='__main__':
    import sys
    if '--summary' in sys.argv:
        summarize()
    else:
        raise SystemExit(main())

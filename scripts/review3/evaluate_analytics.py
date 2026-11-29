"""Fixture-only evaluation through actual Sales and Cross entry points; no cloud/model."""

import csv
import json
import math
import os
import statistics
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from scripts.review3.analytics_golden import TODAY, FixtureConnection, cases, oracle
from src.sales import cross_sql, service
from src.sales.cross_chat import analyze_chat
from src.sales.cross_hybrid import format_rows


def run(output=Path('docs/review3')):
    output.mkdir(parents=True,exist_ok=True)
    results=[]
    conn=FixtureConnection()
    @contextmanager
    def connection(backend):
        yield conn,'postgres',{'orders':'orders','reviews':'reviews'}
    class Rejected:
        def generate(self,**kwargs):
            raise ValueError('controlled_fixture_rejection')
    @contextmanager
    def factory():
        yield Rejected()
    original=cross_sql.answer_sql
    with TemporaryDirectory(prefix='foody-eval-') as temporary, patch.dict(os.environ,{'FOODY_CROSS_ANALYTICS_BACKEND':'postgres','FOODY_ANALYTICS_TRACE_PATH':str(Path(temporary)/'traces.db')}), patch.object(cross_sql,'analytical_connection',connection), patch.object(cross_sql,'answer_sql',lambda q,p,*args:original(q,p,factory)):
        for case in cases():
            for entry in ['sales','cross']:
                started=perf_counter()
                error=None
                result={}
                try:
                    if entry=='sales':
                        result=service.answer_question(conn,None,case['question'],today=TODAY,start_date=case['start'],end_date=case['end'])
                        rows=result['display_rows']
                        plan=result['analysis']['plan']
                    else:
                        result=analyze_chat(conn,case['question'],start=case['start'],end=case['end'],gateway_factory=factory)
                        rows=result['analysis']['supporting_metrics']
                        plan=result['analysis']['plan']
                    expected=oracle(case)
                    comparable=[{k:r.get(k) for k in expected[0]} for r in rows] if expected else rows
                    numeric=cross_sql.same_results(comparable,expected)
                    semantic=(plan['metric'],plan['dimension'],plan['restaurant_ids'],plan['limit'])==(case['metric'],case['dimension'],case['ids'],case['limit'])
                    if not numeric or not semantic:
                        error='E04'
                    # Rendering equality is a regression check, not independent language-quality scoring.
                    answer_ok=bool(result.get('answer')) and numeric
                    from src.sales.cross_router import route_cross
                    route=route_cross(case['question'],[],start=case['start'],end=case['end'],today=TODAY) if not case['ids'] else None
                    if route:
                        assert result['answer']==format_rows(rows,route)
                except Exception as exc:
                    numeric=semantic=answer_ok=False
                    error=type(exc).__name__
                    expected=oracle(case)
                    rows=[]
                results.append({'case_id':case['id'],'entry':entry,'question':case['question'],'filters':[case['start'],case['end']],
                                'expected_plan':case,'expected_rows':expected,'actual_rows':rows,
                                'intent_correct':semantic,'result_correct':numeric,'answer_numeric_coverage':answer_ok,
                                'path':(result.get('sql_details') or {}).get('execution_mode'),
                                'error':error,'latency_ms':(perf_counter()-started)*1000,'request_id':result.get('request_id')})
    conn.db.close()
    times=sorted(r['latency_ms'] for r in results)
    n=len(results)
    summary={'scope':'FIXTURE_ONLY; forced model rejection, NOT Qwen model accuracy or live warehouse acceptance',
             'questions':len(cases()),'executions':n,'intent_accuracy':sum(r['intent_correct'] for r in results)/n,
             'sql_result_accuracy':sum(r['result_correct'] for r in results)/n,
             'semantic_mismatch_rate':sum(not r['intent_correct'] for r in results)/n,
             'answer_numeric_coverage':sum(r['answer_numeric_coverage'] for r in results)/n,
             'fallback_rate':sum(r['path']=='VERIFIED_ANALYTICS_FALLBACK' for r in results)/n,
             'sentiment_case_accuracy':sum(r['result_correct'] for r in results if 'reviews' in r['expected_plan']['metric'])/sum('reviews' in r['expected_plan']['metric'] for r in results),
             'top_n_accuracy':sum(r['result_correct'] for r in results if r['expected_plan']['ranking'])/sum(r['expected_plan']['ranking'] for r in results),
             'p50_ms':statistics.median(times),'p95_ms':times[max(0,math.ceil(.95*n)-1)],
             'errors':{str(e):sum(r['error']==e for r in results) for e in set(r['error'] for r in results) if e},
             'qwen_model_accuracy':None,'live_warehouse_accuracy':None}
    (output/'CROSS_AI_EVALUATION_RESULTS.json').write_text(json.dumps({'summary':summary,'cases':results},ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    fields=['case_id','entry','intent_correct','result_correct','answer_numeric_coverage','path','error','latency_ms','request_id']
    with (output/'CROSS_AI_EVALUATION_RESULTS.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(summary))
    return not summary['errors'] and summary['sql_result_accuracy']==1


if __name__=='__main__':
    raise SystemExit(0 if run() else 1)

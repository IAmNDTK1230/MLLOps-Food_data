"""SELECT-only operational sync diagnosis. No publish, replay or cloud calls."""

from datetime import UTC, datetime


def configuration_issues(flags):
    issues=[]
    if flags.get('FOODY_PUBLIC_SALES_AUTO_SYNC')=='true' and flags.get('FOODY_PUBLIC_REVIEW_AUTO_SYNC')!='true':
        issues.append('SCOPED_SALES_REQUIRES_SCOPED_REVIEW_ORCHESTRATION')
    if flags.get('FOODY_LIVE_EVENT_SYNC_ENABLED')!='true':
        issues.append('OUTBOX_PUBLISHER_DISABLED')
    return issues


def describe_order(conn,order_id):
    if not isinstance(order_id,str) or not 1<=len(order_id)<=160:
        raise ValueError('Invalid order identifier')
    row=conn.execute("SELECT order_id,restaurant_id,order_status,created_at,updated_at FROM fact_order WHERE order_id=%s AND source='live_web'",(order_id,)).fetchone()
    if row is None:
        return None
    events=conn.execute("""SELECT e.event_id,e.event_sequence,e.event_type,e.event_timestamp,e.published_at,
        e.attempts,e.last_error_category,e.s3_object_key,s.cloud_status,s.checked_at
        FROM online_event_outbox e LEFT JOIN live_sync_state s ON s.entity_type='order' AND s.entity_id='outbox:'||e.event_id
        WHERE e.entity_id=%s ORDER BY e.event_sequence""",(order_id,)).fetchall()
    keys=['event_id','sequence','type','occurred_at','published_at','attempts','error_category','s3_key','pipeline_receipt','receipt_checked_at']
    items=[dict(zip(keys,r,strict=True)) for r in events]
    pending=[e for e in items if e['published_at'] is None]
    state='NO_OUTBOX_EVENTS' if not items else 'PUBLICATION_FAILED' if any(e['error_category'] for e in pending) else 'WAITING_FOR_PUBLISHER' if pending else 'INGESTION_OR_MART_PENDING' if any(e['pipeline_receipt']!='SYNCED' for e in items) else 'PIPELINE_RECEIPTS_PRESENT'
    created=row[3]
    age=(datetime.now(UTC)-created).total_seconds() if getattr(created,'tzinfo',None) else None
    return {'order_id':row[0],'restaurant_id':row[1],'operational_status':row[2],
            'source_created_utc':created,'source_updated_utc':row[4],'operational_age_seconds':age,
            'sync_state':state,'events':items,'worker_status':'NOT_CHECKED',
            'cloud_acceptance':'NOT_QUERIED; receipts alone do not prove current RAW/STAGING/mart visibility'}

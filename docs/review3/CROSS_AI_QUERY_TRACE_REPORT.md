# Per-request trace

src/sales/trace.py decorates actual Sales/Cross boundaries; nested calls share request context rather than duplicate trace records. request_id returned to caller and shown by UI. Separate state/analytics_traces.sqlite3, no PG migration or cloud writer. Retention7days/max500records affects only new trace store. Trace failure never hides successful analytics result; trace_statusUNAVAILABLE.

Includes timestamp,scope,questionSHA256,redactedquestion,selectedfilter summary,normalizedplan,entity,metric/polarity,dates/topN,actualSQLmode,redactedSQLtemplate,boundparameter names,validation/execution/semantic states,rowcount/columns,fallbackreasoncodes,RAGpresence,cache-reporting limitation,real stage/total latencies and errorcodes. No result values/customerreview text or credentials persisted. All SQL literal values replaced with placeholders; raw question deliberately not retained. Hashing is not a guarantee of anonymization; operator needs original authorized question to investigate. Unsupported legacy fields stayNOT_REPORTED, not fabricatedPASS.

Instrumentation:route intent/entity resolution,existing SQL validation/execution,Qwengateway inference,answer formatting,total. Nested timers overlap; do not sum as exclusive wallclock. Browser paint/model-init not measured. capture(reuse=True) preserves existing API timing context.

Protected GET /analytics/traces/{request_id} uses existing require_order_operator. New src/ui/analytics_debug.py in BI Cross has manual operator-password input and request lookup; never preloads server token or puts it intoURL. Normal publicOrdering has no debugger. Internal token only Authorizationheader. Database ACL should restrict host account; Linuxtracefile600. Windows ACL owner must verify before multiuser use.

Tests verify redaction,ownership endpoint denial,pathfallback,distinctrequestIDs,failureE05. Trace is source-fixed,not live-deployed. End-to-end traces for historical62.4s cannot be reconstructed retrospectively.

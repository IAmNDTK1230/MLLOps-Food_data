# Grafana No Data — read-only live evidence, 2026-11-29

Prometheus scrape/evaluation interval 15s; dashboard now-1h. Both foody-api and foody-streamlit targets UP with empty lastError. Existing 42 query targets and all 50 candidate targets parsed/executed successfully via Prometheus GET queries. Query syntax success does NOT prove that newly added metrics are deployed.

Every affected target is listed below. Actual /metrics confirms every named collector is registered. Histograms listed as NaN have count=0. Labelled counters without samples cannot prove whether the route was unused or its observer was bypassed; no new inference was created to hide that uncertainty.

| Panel | Existing PromQL / expected metric | Live evidence and cause | Disposition |
|---|---|---|---|
| RAG requests | `sum(foody_rag_requests_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| RAG generation modes | `sum by (generation_mode) (foody_rag_generation_mode_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| Retrieval routes | `sum by (route) (foody_rag_retrieval_route_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| LLM latency P95 | `histogram_quantile(0.95, sum by (le) (rate(foody_llm_latency_seconds_bucket[5m])))` | Registered histogram, count=0; quantile undefined, insufficient observations. | Retain; no fake zero. |
| Sales SQL requests | `sum(foody_sales_queries_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| Sales SQL latency P95 | `histogram_quantile(0.95, sum by (le) (rate(foody_sales_sql_duration_seconds_bucket[5m])))` | Registered histogram, count=0; quantile undefined, insufficient observations. | Retain; no fake zero. |
| Model gateway calls by model/task | `sum by (model,task,status) (foody_model_gateway_requests_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| RAG retrieval latency P95 | `histogram_quantile(0.95, sum by (le) (rate(foody_rag_retrieval_latency_seconds_bucket[5m])))` | Registered histogram, count=0; quantile undefined, insufficient observations. | Retain; no fake zero. |
| RAG grounding and fallback | `sum by (status) (foody_rag_grounding_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| Text-to-SQL Qwen vs fallback | `sum by (mode) (text_to_sql_execution_mode_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| Text-to-SQL validation/execution failures | `sum by (reason) (text_to_sql_validation_failures_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |
| Local Airflow run and quality gate | `foody_pipeline_quality_gate_failed` | Collector registered, no labelled sample. Reads offline completed-batch ledger; cloud outbox task callbacks do not populate this ledger. | Retain; no fake zero. |
| Airflow processed and failed rows | `foody_pipeline_last_rows` | Collector registered, no labelled sample. Reads offline completed-batch ledger; cloud outbox task callbacks do not populate this ledger. | Retain; no fake zero. |
| Live Review and PhoBERT | `sum(foody_phobert_requests_total{status="success"})` | Collector registered, no labelled success sample in current backend. Cache/other workers/process restart may differ; real historic inference does not imply this process counter. | Retain; no fake zero. |
| Live Review and PhoBERT | `sum(foody_live_rag_index_updates_total{status="success"})` | Collector registered, no labelled success sample in current backend. Cache/other workers/process restart may differ; real historic inference does not imply this process counter. | Retain; no fake zero. |
| P95 Cross Analysis Latency | `histogram_quantile(0.95, sum by (le) (rate(cross_analysis_duration_seconds_bucket[5m])))` | Registered histogram, count=0; quantile undefined, insufficient observations. | Retain; no fake zero. |
| Cross routing | `sum by(route,status) (cross_analysis_route_requests_total)` | Collector registered, no labelled sample in current backend; no matching observation. NO TRAFFIC / bypass cannot be distinguished solely from absence. | Retain; no fake zero. |

Working query targets include API requests/errors/P95, service-health series, resource metrics, outbox pending=5 and cloud task markers. Service-health metric existence is not proof all services are healthy. Separate source bugs in RAG observer/Cross selector were already fixed earlier; no additional live traffic or source deployment was authorized here.

Source improvements: queue read failure becomes NaN plus observed=0, not stale success; missing offline ledger rows/duration/gate stay unknown. Added bounded gauges for pending age, pause, heartbeat age, gate age, last batch counts, RAW load marker and dbt callback age. dbt callback age is explicitly not mart business freshness; no Snowflake lag is invented without a RAW marker.

Prepared candidate config/monitoring/foody-devops.review.json: 41 panels / 50 query expressions. Eight new monitoring panels; offline ledger panels relabelled/described; empty latency/RAG panels explain missing observations. No panels removed because no existing meaningful panel was proven obsolete. Current devops/grafana/dashboards/foody-devops.json is a LIVE bind mount and was NOT replaced. Candidate is outside provisioning; apply only after separately approved backend deployment.

NOT LIVE VERIFIED: new gauges, modified System Health card, candidate provisioning. No production synthetic observations, cloud writes, dashboard API mutations, container recreation or expensive RAG traffic were performed.

Confirmed health selector fix: review-only Airflow has scheduler only, not an HTTP webserver. Compose now passes that mode to backend/BI and the source collector reads heartbeat. This removes a false service DOWN after deployment while preserving the separately reported paused DAG. Current live source still uses the old HTTP check.

# Grafana panel verification

Date: 2026-11-26 (Asia/Saigon). Evidence captured at 02:15:26 UTC / 09:15:26 Vietnam. All original expressions were sent to the live Prometheus API; all returned successful query envelopes. Later services exited, so updated queries are parsed offline, not claimed live-verified or saved in Grafana. All 38 panels and their IDs are retained; 47 updated expressions parsed successfully with promtool v3.5.5 in a network-disabled disposable container.

Status meanings: **PASS** = captured numeric response, not end-to-end feature acceptance; **NO TRAFFIC** = zero observations in the metric/window (not proof no requests through an uninstrumented path); **METRIC MISSING** = empty selector/aggregation, requiring contextual diagnosis; **QUERY ERROR** = wrong semantic metric in panel 12, not syntax failure; **BLOCKED** = live/saved verification unavailable; **NOT TESTED** = feature/render verification not executed. No metric was filled with synthetic production data.

The following entries list each panel's existing PromQL, expected source and observed existence/result. They preserve the original queries even where changed. Raw values and labels are in `live_probe.json`; source query fixes parse successfully but post-fix runtime verification is BLOCKED.


## 1. API requests/min

- Existing PromQL: `sum(rate(foody_api_requests_total[5m])) * 60`
- Expected metric: `foody_api_requests_total`.
- Captured status: **PASS**; series=1; values=8.000449148022344. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 2. API error rate

- Existing PromQL: `(sum(rate(foody_api_requests_total{status=~"5.."}[5m])) or vector(0)) / clamp_min(sum(rate(foody_api_requests_total[5m])), 0.001)`
- Expected metric: `foody_api_requests_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 3. API latency P95

- Existing PromQL: `histogram_quantile(0.95, sum by (le) (rate(foody_api_request_duration_seconds_bucket[5m])))`
- Expected metric: `foody_api_request_duration_seconds_bucket`.
- Captured status: **PASS**; series=1; values=0.23499999999999996. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 4. RAG requests

- Existing PromQL: `sum(foody_rag_requests_total)`
- Expected metric: `foody_rag_requests_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Labeled RAG series absent; observer missing on canonical hybrid review path, and no RAG observations since process start. Added observer in source; preserved real absence. Historical requests outside window.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 5. RAG generation modes

- Existing PromQL: `sum by (generation_mode) (foody_rag_generation_mode_total)`
- Expected metric: `foody_rag_generation_mode_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Labeled RAG series absent; observer missing on canonical hybrid review path, and no RAG observations since process start. Added observer in source; preserved real absence. Historical requests outside window.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 6. Retrieval routes

- Existing PromQL: `sum by (route) (foody_rag_retrieval_route_total)`
- Expected metric: `foody_rag_retrieval_route_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Labeled RAG series absent; observer missing on canonical hybrid review path, and no RAG observations since process start. Added observer in source; preserved real absence. Historical requests outside window.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 7. LLM latency P95

- Existing PromQL: `histogram_quantile(0.95, sum by (le) (rate(foody_llm_latency_seconds_bucket[5m])))`
- Expected metric: `foody_llm_latency_seconds_bucket`.
- Captured status: **NO TRAFFIC**; series=1; values=NaN. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Zero histogram observations, zero five-minute count increase, 20 scrape samples per target. Valid query; no quantile can be estimated. Hybrid timing observer fixed in source. No inference executed.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 8. LLM input/output tokens

- Existing PromQL: `sum(foody_llm_input_tokens_total)`
- Expected metric: `foody_llm_input_tokens_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `sum(foody_llm_output_tokens_total)`
- Expected metric: `foody_llm_output_tokens_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: RAG token scope; valid zero does not count existing SQL gateway tokens. Clarified description.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 11. Sales SQL requests

- Existing PromQL: `sum(foody_sales_queries_total)`
- Expected metric: `foody_sales_queries_total`.
- Captured status: **PASS**; series=1; values=1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 12. Cross-analysis requests

- Existing PromQL: `sum(foody_cross_analysis_requests_total)`
- Expected metric: `foody_cross_analysis_requests_total`.
- Captured status: **QUERY ERROR**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Updated PromQL: `sum(cross_analysis_requests_total{job="foody-api"})`. Offline syntax **PASS**; updated live result **BLOCKED**.

- Root cause / fix: Legacy counter absent while canonical counter has backend=1. Corrected semantic selector and job scope. Canonical early-return branch coverage remains incomplete.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 13. Sales SQL latency P95

- Existing PromQL: `histogram_quantile(0.95, sum by (le) (rate(foody_sales_sql_duration_seconds_bucket[5m])))`
- Expected metric: `foody_sales_sql_duration_seconds_bucket`.
- Captured status: **NO TRAFFIC**; series=1; values=NaN. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: No recent duration observations in five-minute window; historical totals do not imply recent histogram samples. No synthetic zero added.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 14. Service health

- Existing PromQL: `foody_service_health`
- Expected metric: `foody_service_health`.
- Captured status: **PASS**; series=8; values=1, 1, 1, 1, 1, 1, 1, 1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 15. Model gateway calls by model/task

- Existing PromQL: `sum by (model,task,status) (foody_model_gateway_requests_total)`
- Expected metric: `foody_model_gateway_requests_total`.
- Captured status: **PASS**; series=1; values=4. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 16. RAG retrieval latency P95

- Existing PromQL: `histogram_quantile(0.95, sum by (le) (rate(foody_rag_retrieval_latency_seconds_bucket[5m])))`
- Expected metric: `foody_rag_retrieval_latency_seconds_bucket`.
- Captured status: **NO TRAFFIC**; series=1; values=NaN. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Zero histogram observations, zero five-minute count increase, 20 scrape samples per target. Valid query; no quantile can be estimated. Hybrid timing observer fixed in source. No inference executed.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 17. RAG grounding and fallback

- Existing PromQL: `sum by (status) (foody_rag_grounding_total)`
- Expected metric: `foody_rag_grounding_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Existing PromQL: `sum(foody_rag_fallback_total)`
- Expected metric: `foody_rag_fallback_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `sum(foody_rag_insufficient_evidence_total)`
- Expected metric: `foody_rag_insufficient_evidence_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 18. Text-to-SQL Qwen vs fallback

- Existing PromQL: `sum by (mode) (text_to_sql_execution_mode_total)`
- Expected metric: `text_to_sql_execution_mode_total`.
- Captured status: **PASS**; series=1; values=2. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 19. Text-to-SQL validation/execution failures

- Existing PromQL: `sum by (reason) (text_to_sql_validation_failures_total)`
- Expected metric: `text_to_sql_validation_failures_total`.
- Captured status: **PASS**; series=1; values=1. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `sum(text_to_sql_execution_failures_total)`
- Expected metric: `text_to_sql_execution_failures_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 20. Local Airflow run and quality gate

- Existing PromQL: `foody_pipeline_last_run_failed`
- Expected metric: `foody_pipeline_last_run_failed`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `foody_pipeline_quality_gate_failed`
- Expected metric: `foody_pipeline_quality_gate_failed`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Local non-fixture batch ledger NOT_CONFIGURED; cloud DAG outcomes use different metrics. Clarified description; no invented local rows/quality values.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 21. Airflow processed and failed rows

- Existing PromQL: `foody_pipeline_last_rows`
- Expected metric: `foody_pipeline_last_rows`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Local non-fixture batch ledger NOT_CONFIGURED; cloud DAG outcomes use different metrics. Clarified description; no invented local rows/quality values.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 22. Last Airflow success

- Existing PromQL: `foody_pipeline_last_success_timestamp_seconds`
- Expected metric: `foody_pipeline_last_success_timestamp_seconds`.
- Captured status: **PASS**; series=1; values=1795659286.715739. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Observed timestamp is cloud_incremental; does not prove a local batch publication. No query change.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 23. Visible host memory

- Existing PromQL: `foody_host_memory_usage_ratio`
- Expected metric: `foody_host_memory_usage_ratio`.
- Captured status: **PASS**; series=2; values=0.597, 0. Metric existence: yes; NaN is not an absent series.

- Updated PromQL: `foody_host_memory_usage_ratio{job="foody-api"}`. Offline syntax **PASS**; updated live result **BLOCKED**.

- Root cause / fix: Original query included Streamlit unrefreshed zero-initialized backend-owned gauges. Added backend job filter.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 24. Backend resident memory

- Existing PromQL: `foody_process_resident_memory_bytes`
- Expected metric: `foody_process_resident_memory_bytes`.
- Captured status: **PASS**; series=2; values=167534592, 0. Metric existence: yes; NaN is not an absent series.

- Updated PromQL: `foody_process_resident_memory_bytes{job="foody-api"}`. Offline syntax **PASS**; updated live result **BLOCKED**.

- Root cause / fix: Original query included Streamlit unrefreshed zero-initialized backend-owned gauges. Added backend job filter.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 25. Configured local compute cost estimate

- Existing PromQL: `foody_local_estimated_cost`
- Expected metric: `foody_local_estimated_cost`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Optional labeled series absent; feature/configuration activity not exercised, so exact absence cause NOT TESTED. No fabricated values or runtime configuration changes.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 26. Active configured alerts

- Existing PromQL: `sum(ALERTS{alertstate="firing"}) or vector(0)`
- Expected metric: `ALERTS`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Existing zero fallback produces 0 when no firing ALERTS; this alone cannot establish rule/notification health. Rule-source checks only; no alert injection.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 27. Visible CPU usage

- Existing PromQL: `foody_visible_cpu_percent`
- Expected metric: `foody_visible_cpu_percent`.
- Captured status: **PASS**; series=2; values=7.7, 0. Metric existence: yes; NaN is not an absent series.

- Updated PromQL: `foody_visible_cpu_percent{job="foody-api"}`. Offline syntax **PASS**; updated live result **BLOCKED**.

- Root cause / fix: Original query included Streamlit unrefreshed zero-initialized backend-owned gauges. Added backend job filter.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 28. Visible GPU usage

- Existing PromQL: `foody_visible_gpu_percent`
- Expected metric: `foody_visible_gpu_percent`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Optional labeled series absent; feature/configuration activity not exercised, so exact absence cause NOT TESTED. No fabricated values or runtime configuration changes.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 29. Visible VRAM used

- Existing PromQL: `foody_visible_vram_used_bytes`
- Expected metric: `foody_visible_vram_used_bytes`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Optional labeled series absent; feature/configuration activity not exercised, so exact absence cause NOT TESTED. No fabricated values or runtime configuration changes.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 30. Live order lifecycle

- Existing PromQL: `foody_live_orders_created_total`
- Expected metric: `foody_live_orders_created_total`.
- Captured status: **PASS**; series=2; values=0, 0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `foody_live_orders_delivered_total`
- Expected metric: `foody_live_orders_delivered_total`.
- Captured status: **PASS**; series=2; values=0, 0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `foody_live_orders_cancelled_total`
- Expected metric: `foody_live_orders_cancelled_total`.
- Captured status: **PASS**; series=2; values=0, 0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Unlabeled counters expose valid zeros; optional labeled enrichment/index updates can remain absent until a matching observation. No live order/review created.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 31. Live Review and PhoBERT

- Existing PromQL: `foody_live_reviews_submitted_total`
- Expected metric: `foody_live_reviews_submitted_total`.
- Captured status: **PASS**; series=2; values=0, 0. Metric existence: yes; NaN is not an absent series.

- Existing PromQL: `sum(foody_phobert_requests_total{status="success"})`
- Expected metric: `foody_phobert_requests_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Existing PromQL: `sum(foody_live_rag_index_updates_total{status="success"})`
- Expected metric: `foody_live_rag_index_updates_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Unlabeled counters expose valid zeros; optional labeled enrichment/index updates can remain absent until a matching observation. No live order/review created.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 32. Live Snowflake sync outcomes

- Existing PromQL: `sum by (status) (foody_live_snowflake_sync_total)`
- Expected metric: `foody_live_snowflake_sync_total`.
- Captured status: **METRIC MISSING**; series=0; values=empty vector. Metric existence: no matching series for this expression at capture.

- Root cause / fix: Optional labeled series absent; feature/configuration activity not exercised, so exact absence cause NOT TESTED. No fabricated values or runtime configuration changes.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 33. Cross Analysis Requests

- Existing PromQL: `sum(cross_analysis_requests_total)`
- Expected metric: `cross_analysis_requests_total`.
- Captured status: **PASS**; series=1; values=1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Canonical counters/routes present for observed paths. Early-return branch coverage incomplete; no new requests or backfill.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 34. Qwen Generated Answers

- Existing PromQL: `sum(cross_analysis_qwen_generated_total)`
- Expected metric: `cross_analysis_qwen_generated_total`.
- Captured status: **PASS**; series=1; values=1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Canonical counters/routes present for observed paths. Early-return branch coverage incomplete; no new requests or backfill.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 35. Cross Analysis Fallback Rate

- Existing PromQL: `sum(rate(cross_analysis_fallback_total[5m])) / clamp_min(sum(rate(cross_analysis_requests_total[5m])), 0.001)`
- Expected metric: `cross_analysis_fallback_total`, `cross_analysis_requests_total`.
- Captured status: **PASS**; series=1; values=0. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Canonical counters/routes present for observed paths. Early-return branch coverage incomplete; no new requests or backfill.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 36. P95 Cross Analysis Latency

- Existing PromQL: `histogram_quantile(0.95, sum by (le) (rate(cross_analysis_duration_seconds_bucket[5m])))`
- Expected metric: `cross_analysis_duration_seconds_bucket`.
- Captured status: **NO TRAFFIC**; series=1; values=NaN. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: No recent duration observations in five-minute window; historical totals do not imply recent histogram samples. No synthetic zero added.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 37. Cloud stage outcomes

- Existing PromQL: `foody_cloud_stage_success`
- Expected metric: `foody_cloud_stage_success`.
- Captured status: **PASS**; series=4; values=1, 1, 1, 1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 38. Outbox pending events

- Existing PromQL: `foody_online_event_pending`
- Expected metric: `foody_online_event_pending`.
- Captured status: **PASS**; series=2; values=0, 0. Metric existence: yes; NaN is not an absent series.

- Updated PromQL: `foody_online_event_pending{job="foody-api"}`. Offline syntax **PASS**; updated live result **BLOCKED**.

- Root cause / fix: Original query included Streamlit unrefreshed zero-initialized backend-owned gauges. Added backend job filter.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 39. Cross routing

- Existing PromQL: `sum by(route,status) (cross_analysis_route_requests_total)`
- Expected metric: `cross_analysis_route_requests_total`.
- Captured status: **PASS**; series=1; values=1. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Canonical counters/routes present for observed paths. Early-return branch coverage incomplete; no new requests or backfill.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## 40. Last successful cloud update age (seconds)

- Existing PromQL: `time() - max(foody_pipeline_last_success_timestamp_seconds{source="cloud_incremental"})`
- Expected metric: `foody_pipeline_last_success_timestamp_seconds`.
- Captured status: **PASS**; series=1; values=38.00626087188721. Metric existence: yes; NaN is not an absent series.

- Root cause / fix: Captured numeric data or scope-specific absence shown above; no evidence here of a scrape outage. No feature traffic generated.
- Verification: initial live query envelope success in `live_probe.json`; current source expression parses with promtool. Saved Grafana ingestion/browser rendering **BLOCKED/NOT TESTED**.


## Focused checks and outstanding verification

- PASS: 16 offline tests, 2 deliberately deselected; Ruff and formatting for three Python files; Python compilation of three files; all 47 PromQL expressions parsed.
- Initial selection: 16 passed, 2 failed before API request execution because the unchanged CI network guard rejects Windows asyncio socketpair. Those endpoint tests remain BLOCKED; no guard was weakened. Final selected run: 16 passed, 2 deselected.
- First promtool harness attempt failed due to Windows CRLF entering Linux sh; corrected to LF bytes and all expressions parsed. No dashboard syntax defect was implicated.
- BLOCKED: post-fix queries against running Prometheus and authenticated saved Grafana dashboard, as Foody containers stopped during audit. Anonymous dashboard API had returned 401; configured credential attempt later encountered connection failure. No secret displayed.
- NOT TESTED: browser rendering, model inference, deployment of modified image-resident Python, new RAG requests, cloud DAG rows, full user-traffic coverage. No end-to-end PASS is claimed.
- Next safe verification after an independently authorized restart/rebuild: GET targets and each existing/updated expression; compare saved dashboard UID foody-review2 to source; inspect raw/absent/count/increase results. Only with explicit request authorization and telemetry isolation should review inference be exercised. Do not trigger cloud DAGs or manufacture sample observations.

## Offline evaluation of updated queries against captured real samples

**PASS:** all five changed expressions (panels 12, 23, 24, 27 and 38) were evaluated with `promtool test rules` using the exact previously captured real Prometheus values and labels. The Cross selector returns the captured backend count of 1; the four backend gauge filters retain the captured backend values and exclude the unrefreshed Streamlit series. Relative test timestamps are an offline fixture convention; no samples were sent to production or represented as new live observations. Evidence: `logs/monitoring_audit_20261126/captured_query_tests.yml` and `captured_query_verification.json`.

The first evaluation attempt could not create temporary storage in a read-only container. The successful retry kept the root filesystem read-only and used a disposable 64 MiB `/tmp` tmpfs, no network, no accepted volumes and only the fixture file mounted read-only. This is query-evaluation evidence, not post-fix live or saved Grafana acceptance. Live verification remains BLOCKED.

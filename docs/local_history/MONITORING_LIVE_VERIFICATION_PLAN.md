# MONITORING LIVE VERIFICATION PLAN

Date: 2026-11-26 (Asia/Saigon). Branch `feature/foody-cicd-integration`, uncommitted index/worktree on base `65eadd438885bf0ca0732431c2f661e49a116d2d`.

**Live acceptance: BLOCKED pending separately authorized restart and deployment.** No live request was sent to induce observations in this task. No post-deployment PASS is claimed.

## Source changes present

The hybrid review helper forwards returned RAG telemetry once. Panel 12 selects canonical cross_analysis_requests_total with foody-api job scope. Four backend gauges have the same job scope. All 38 panels remain. Earlier evidence parsed 47 expressions and evaluated five changed expressions against captured real samples; those historical results are not new live verification.

The requested placeholder is in src/ui/cross_chat_view.py::render_cross_chat: “Đặt câu hỏi về đánh giá và trải nghiệm khách hàng...”. The separate app/app.py “Ask Review AI” field still has “Ví dụ: Khách hàng khen món nào nhiều nhất?”. Its key/input processing and all sales/revenue routing remain intact. No revenue capability was removed.

## Future image deployment proposal — owner approval required

Run the following only after the owner separately approves accepted-image deployment, confirms that foody-rag-review2:local still identifies the accepted source/dependency base, and chooses the new review tag. The source checkout has no model/data volumes: never run its demo Compose up directly. Build from the checkout, but start through the original project. This block is documentation, not an action performed by this task.

```powershell
$projectRoot = '<LOCAL_PATH>
$checkout = '<LOCAL_PATH>
Set-Location -LiteralPath $projectRoot
$acceptedImage = (docker inspect --format '{{.Config.Image}}' foody-full-demo-rag-backend-1).Trim()
$acceptedId = (docker inspect --format '{{.Image}}' foody-full-demo-rag-backend-1).Trim()
docker image inspect $acceptedImage --format '{{.Id}}'
# Owner must verify the displayed ID matches $acceptedId before continuing.
$reviewTag = 'foody-rag-review2:owner-review-20261126'
docker build --build-arg "BASE_IMAGE=$acceptedImage" -t $reviewTag -f (Join-Path $checkout 'Dockerfile.devops') $checkout
if ($LASTEXITCODE -ne 0) { throw 'Review image build failed' }
$override = Join-Path $projectRoot 'logs/reviewed-source-image.yml'
@"
services:
  rag-backend:
    image: $reviewTag
  streamlit:
    image: $reviewTag
"@ | Set-Content -LiteralPath $override -Encoding UTF8
. .\demo_compose.ps1 -WithAirflow:$false
docker compose @compose -f $override config --quiet --no-env-resolution
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed' }
docker start foody-full-demo-postgres-1 foody-full-demo-prometheus-1 foody-full-demo-grafana-1
docker compose @compose -f $override up -d --no-deps --no-build rag-backend streamlit
```

No down, volume removal, setup/seed/migration, --build on service startup or new project name is part of this proposal. Model assets remain mounted from the original project. The new tag does not overwrite the accepted tag. These commands would recreate two accepted containers with new source, so they require explicit deployment approval and an owner rollback plan. They do not start Qwen or Airflow. Existing private env stays in the original installation and must never be printed or copied to Git. Verify project name foody-full-demo and unchanged named volumes before authorizing up. Source HEAD is still the base until the owner commits; use the final reviewed index/commit, not the base SHA, as deployment provenance.

## Evidence to collect after authorization

Use read-only Prometheus GET /api/v1/targets and /api/v1/query. Record UTC observation time, exporter process_start_time_seconds, target lastError and sample coverage. Backend and Streamlit targets should be UP at 15s intervals. Check the saved Grafana UID foody-review2 via authenticated local API, never displaying credentials; compare panel expressions with checked-in JSON. Wait for at least two genuine scrapes before judging rate calculations. No fake data or zero substitution.

| Area | Query/evidence | Interpretation |
|---|---|---|
| API | sum(rate(foody_api_requests_total[5m])) * 60, error status counters, request duration buckets | Distinguish successful metrics/health GETs from feature traffic |
| RAG requests | foody_rag_requests_total; absent(foody_rag_requests_total) | Empty labeled series before an observation is METRIC MISSING/NO TRAFFIC, not numeric zero |
| Hybrid retrieval route | sum by(route)(foody_rag_retrieval_route_total) | Only genuine retrieval requests should create route series; SQL-only review routes do not |
| Generation mode | sum by(generation_mode)(foody_rag_generation_mode_total) | Preserve qwen/extractive/none results honestly |
| Retrieval timing | foody_rag_retrieval_latency_seconds_count; sum(increase(foody_rag_retrieval_latency_seconds_count[5m])); histogram_quantile(0.95,sum by(le)(rate(foody_rag_retrieval_latency_seconds_bucket[5m]))) | Count 0 with enough scrapes implies no observed timing; NaN is expected, not fabricated 0 |
| RAG Qwen timing | foody_llm_latency_seconds_count and bucket P95 | RAG-only scope; generic SQL gateway calls do not populate it |
| Model gateway | sum by(model,task,status)(foody_model_gateway_requests_total), gateway token/duration metrics | Use actual recorded calls; no forced generation for charts |
| Cross | sum(cross_analysis_requests_total{job="foody-api"}) | Legacy foody_cross_analysis_requests_total is not canonical; early-return dispatch paths still have incomplete coverage |
| SQL | text_to_sql_validation_failures_total, text_to_sql_execution_mode_total, text_to_sql_fallback_total | Zero and absent series differ; never force unsafe SQL or a production failure to create data |
| Airflow local | foody_pipeline_last_rows, pipeline quality/run gauges; outputs/airflow/runs ledger status | Local NOT_CONFIGURED means no accepted non-fixture local run; not cloud row zero |
| Cloud | foody_cloud_stage_success, source="cloud_incremental" success timestamp | Observe existing scheduled evidence only with cloud-operation authorization; no manual DAG triggers |

If no matching real traffic occurred, record NO TRAFFIC. If real authorized retrieval occurred but its observer metrics do not move, investigate instrumentation rather than claiming NO TRAFFIC. No histogram latency can be accepted without actual observations; default 10-second finite buckets cannot resolve longer SQL/gateway/retrieval tails accurately.

Controlled inference requires a separate approved nonproduction route, explicit telemetry isolation, blocked cloud writes and a model resource budget. Do not send production smoke questions, start costly models, alter accepted telemetry, trigger DAGs or change existing data to fill panels. The existing mock observer tests demonstrate source behavior only. Rendering, full RAG/Qwen generation, cloud data tests and post-deployment dashboard acceptance remain NOT TESTED/BLOCKED.

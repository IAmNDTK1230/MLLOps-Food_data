# Grafana submission cleanup — 2026-11-29

Owner explicitly authorized removal of ALL currently empty panels; this supersedes earlier preserve-empty-panel guidance. Query snapshot uses actual Prometheus data, no generated traffic.

Removed panels:
- RAG requests
- RAG generation modes
- Retrieval routes
- LLM latency P95
- Sales SQL requests
- Sales SQL latency P95
- Model gateway calls by model/task
- RAG retrieval latency P95
- Text-to-SQL Qwen vs fallback
- Airflow processed and failed rows
- P95 Cross Analysis Latency
- Cross routing

Removed empty query targets only from: RAG grounding and fallback, Text-to-SQL validation/execution failures, Local Airflow run and quality gate, Live Review and PhoBERT. Retained remaining real observations, including real zero counters.

Canonical provisioned JSON and nonprovisioned review candidate now match:21 panels /25 queries. Compact two-column layout, UID/datasource preserved. Collectors/business logic/volumes unchanged. Source and JSON validation PASS; live provisioning verification follows below. No Grafana container recreation.

Live verification: Grafana file provisioning automatically applied the canonical JSON; authenticated GET confirmed21 panels/25 targets. No restart/recreation or dashboard API write. Browser rendering not separately tested.

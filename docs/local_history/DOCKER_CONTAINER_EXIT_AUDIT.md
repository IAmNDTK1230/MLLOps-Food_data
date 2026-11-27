# DOCKER CONTAINER EXIT AUDIT

Date: 2026-11-26 (Asia/Saigon). Branch `feature/foody-cicd-integration`, uncommitted index/worktree on base `65eadd438885bf0ca0732431c2f661e49a116d2d`.

**Likely cause: externally requested coordinated project stop. Exact initiating operator/script/Desktop action UNKNOWN.** No accepted container was started, rebuilt, recreated, removed or stopped by this integration task.

Docker Engine is currently available (29.8.1). The eight retained containers belong to Compose project foody-full-demo. Their labels point to the original extracted working directory and the same docker-compose.yml, docker-compose.devops.yml, docker-compose.demo.yml and docker-compose.airflow.yml files. They are not the audit checkout's project.

| Service | Exit | Finished UTC (add 7h for Vietnam) | OOMKilled |
|---|---:|---|---|
| airflow | 143 | 2026-11-26T02:17:07.537180008Z | False |
| rag-backend | 0 | 2026-11-26T02:17:09.31878212Z | False |
| streamlit | 0 | 2026-11-26T02:17:10.348187785Z | False |
| ordering-web | 0 | 2026-11-26T02:17:08.084006041Z | False |
| prometheus | 0 | 2026-11-26T02:17:07.349189267Z | False |
| grafana | 0 | 2026-11-26T02:17:07.321647935Z | False |
| qwen | 0 | 2026-11-26T02:17:09.556035096Z | False |
| postgres | 0 | 2026-11-26T02:17:09.117264097Z | False |

Retained events show simultaneous signal 15 kill/stop requests for seven project services at 02:17:07 UTC / 09:17:07 Vietnam, followed by PostgreSQL's signal 2 at 02:17:08. Backend lifecycle logs show graceful shutdown. A later signal 9 event for Streamlit is present at 02:17:10, although its recorded final exit code is 0; no OOM is recorded. Airflow exit 143 is consistent with SIGTERM. RestartCount is 0 for these containers.

This cluster and explicit stop events support a stop operation rather than independent application failures or memory exhaustion. Docker events do not identify the API caller. Bounded Desktop log inspection found no matching shutdown/restart marker, which does not prove Desktop was uninvolved. Current Engine availability does not prove its state at the earlier instant. The exact distinction between a Compose/operator/script stop and a Desktop operation is **BLOCKED by insufficient attribution evidence**, not invented. Raw customer/request logs were not exported; only sanitized lifecycle timestamps/categories and event IDs/signals were retained in local evidence.

The task ran only read-only Docker inspection/configuration plus a separately tagged CI image build and ephemeral nonproduction smoke/parser containers. No accepted mounts or host ports were attached to those tests. No prune, volume deletion, accepted image retagging, model load, cloud workflow or accepted service restart occurred.

## Commands prepared for owner review — NOT EXECUTED

Use the original project directory and existing containers/volumes, not the source-only checkout. Avoid generic start_demo.ps1 for a read-only verification restart: it calls setup_demo.ps1, which can perform migrations/seeding and broader startup.

A limited restart, only after explicit approval, can reuse the existing containers without recreation and leave Qwen/Airflow stopped:

```powershell
Set-Location -LiteralPath '<LOCAL_PATH>
docker start foody-full-demo-postgres-1 foody-full-demo-prometheus-1 foody-full-demo-grafana-1
docker start foody-full-demo-rag-backend-1 foody-full-demo-streamlit-1
```

This starts the existing image; it does not deploy the new Python source. Qwen remains DOWN until an explicitly approved model startup. Do not start Airflow merely to populate panels: scheduled cloud DAGs may write to AWS/Snowflake. No costly inference or cloud processing is authorized here. The separately running airflow project is not part of this Foody restart proposal.

Image deployment requires a further approval; see MONITORING_LIVE_VERIFICATION_PLAN.md for a uniquely tagged build and an image-only Compose override that preserves original path/volume ownership.

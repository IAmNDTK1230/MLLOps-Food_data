# Docker reproducibility

R3-DOCKER:6Compose configs PASS(demo,airflow,cloud,api,portable,portable_gpu). Backend hostnamepostgres/shared network verified.8Dockerfiles static PASS;2portable external contexts documented. Private configs/model/data remain mounts, no assets baked by this task.

Docker29.8.1 recovered during run. API/Ordering/BI/Qwen/Grafana health200. Current backend/BI/Ordering sha256:a786974fd9cbf883fb758e54625d7d1652a2dc0c1c781fa93f68bb4d4aa8220b. No accepted service started/recreated/deployed by this task. Existing container streaming source hash differs from latest host file, so no latest-source live acceptance.

Linux CI existing image foody-ci-review:source-git-20261128: networknone,readonly source,memory1g,CPU2,PID256,tmpfs256m,only Review3 evidence writable;638passed/49skipped. Existing API image foody-ci-review:api-20261128 smoke networknone PASS: routes load, absent model503. No new image build claimed.

Streamlit→backend REST; browser WebSocket UI; backend→Qwen serviceDNS HTTP; persistent PostgreSQL; embedded mounted Chroma/BM25 rather than standalone vectorDB server. New opt-in chat SQLite on state mount, no PG schema changes. GPU host/runtime compatibility and clean-machine startup NOT TESTED.

Clean-room procedure (not executed):
1. Separate approved machine, exact authorized artifact versions/checksums/licenses and source.
2. Docker/Compose; private local passwords; correct relative model/data mounts; no cloud credentials for local mode.
3. Compose config and inspect project/ports/mounts before initial setup; never reference accepted production data.
4. Documented setup/start on isolated project; owner approval for target initialDBsetup. Verify menu/cart/API/citations/missing-model handling/monitoring.
5. Isolated authorized order/review/restart tests, controlled resource benchmark and deployment/rollback rehearsal.
Clone-only lacks private weights/data by design. No claim that a clean docker compose up already passed.

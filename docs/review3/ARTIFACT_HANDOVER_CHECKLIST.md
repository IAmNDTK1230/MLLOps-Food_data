# Artifact handover

|Artifact|Status|Action|
|---|---|---|
|Genuine checkout/history|PASS base|db961723,hosted5/5CI;metadata unchanged|
|Review3 additions|PARTIAL|MAIN_ROOT only,review allowlist before commit/integration|
|Private absa/relevance hashes|PASS|accepted internal policy,not public rights|
|QwenGGUF/MiniLMONNX|PASS presence|versions preserved,no retrain/load|
|Public dataset/model URL|BLOCKED|owner verifies rights/access/provenance|
|Accepted portableZIP|PRESERVED|not rebuilt/modified/integrity-retested here|
|Clean-machine/CD/rollback|BLOCKED|separate approved target required|
|ThesisPDF/printed copies|PARTIAL|draft read-only audit,owner finalizes|
|HumanUAT|BLOCKED|real respondents required|
|Slides/video14,15,18|NOT_APPLICABLE|other members,no PASS|

Cloud creds/privateenv,databases,weights/indexes,logs/caches/ZIP remain outsideGit. Do not blanketcopyMAIN_ROOT.

Review source-only allowlist: new src/llm/streaming.py,src/ui/chat_store.py/chat_history_view.py/qwen_stream_view.py,src/security/review_content.py; modified src/ui/cross_chat_view.py,src/rag/schemas.py,src/rag_v3/service.py,app/api.py,requirements-demo.txt,docker-compose.yml,.env.example,tests/conftest.py; tests/test_review3_features.py; scripts/review3; docs/review3; .github/workflows/review3-deploy.yml,.github/actionlint.yaml. MAIN_ROOT restored tests/test_demo_progression.py and scripts/ci/dbt_offline_entrypoint.py from already accepted checkout semantics. Preserve genuine newer ci.yml,manual-onlyrelease.yml and remote-only files. No transfer/staging/commit/push performed.

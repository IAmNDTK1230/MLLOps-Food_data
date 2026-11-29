# Task3 gap analysis

Review ngày 2026-11-29 (Asia/Saigon). Git base db961723a24b0afc8af24ddae2a1fb02c8bf206e; bổ sung MAIN_ROOT chưa commit/push/deploy. Genuine checkout được giữ nguyên.

Đối chiếu đúng bảng STT1–18 cuối tài liệu gốc `C:/Users/ASUS/Downloads/kiem-tra-khoi-luong-task-3-truoc-review-lan-3.docx`, không nhầm với các mục1.1–6.4 phần thuyết minh.

|ID|Hạng mục|Status|Source|Giới hạn / bước tiếp|
|---|---|---|---|---|
|1|UI/UX, history, feedback|PARTIAL|src/ui/cross_chat_view.py; chat_store.py; chat_history_view.py|Opt-in SQLite + votes/correction tested; chưa live deploy.|
|2|Streaming LLM/RAG|PARTIAL|src/llm/streaming.py; src/ui/qwen_stream_view.py; app/api.py|SSE Qwen thực, operator-only/default off; RAG vẫn buffer để kiểm chứng citation.|
|3|Quantization/runtime|PASS|docker-compose.yml; models/qwen_v3; models/embeddings|Q4_K_M GGUF/MiniLM ONNX hiện diện; không khẳng định speedup.|
|4|Benchmark latency/memory|PARTIAL|scripts/review3/benchmark_readonly.py; INFERENCE_BENCHMARK.csv|18 mẫu BM25 thật; thiếu paired baseline, memory/TTFT/TPS.|
|5|Citation & guardrails|PARTIAL|src/rag_v3; src/security/review_content.py|Fixture source-injection/citation/refusal; regex không bảo đảm mọi jailbreak.|
|6|CI/CD tự động|PARTIAL|.github/workflows; scripts/review3/Deploy-Foody.ps1|CI base5/5; CD mới disabled, chưa configured/verified target.|
|7|Docker microservices|PARTIAL|docker-compose*.yml; demo_compose.ps1|6configs PASS; isolated API smoke PASS; clean machine chưa thử.|
|8|Monitoring/logging|PARTIAL|devops; src/monitoring|2targets UP;42queries valid,13empty/4nonfinite; RAG histogram chưa có observations, có Sales/Cross telemetry mới.|
|9|Unit/integration|PARTIAL|tests; scripts/ci/safety_plugin.py|Linux638passed/49skipped; không phải full live PG/model/cloud acceptance.|
|10|Load/stress|BLOCKED|scripts/review3/load.js|k6 chưa cài, chưa có isolated RAG target/budget; không số RPS.|
|11|Human UAT|BLOCKED|UAT_TEST_PLAN.md; UAT_QUESTIONNAIRE.md|Không có phản hồi thật được xác minh; n=0, không có CSAT/SUS.|
|12|Thesis60–100pages/6chapters|PARTIAL|THESIS_AND_REFERENCES_AUDIT.md|Có draft; pagination/six chapters chưa chứng minh.|
|13|IEEE/APA/plagiarism|BLOCKED|THESIS_AND_REFERENCES_AUDIT.md|Cần chuẩn hóa references và báo cáo plagiarism chính thức.|
|14|Slides|NOT_APPLICABLE|Other team member|OUT OF SCOPE, không đánh dấu PASS.|
|15|Slide presentation checks|NOT_APPLICABLE|Other team member|OUT OF SCOPE, không đánh dấu PASS.|
|16|Source/README/Docker/API docs|PARTIAL|README.md; app/api.py; genuine checkout|Baseline CI thật; Review3 source chưa commit/integrate remote.|
|17|Public artifacts/datasets|PARTIAL|config/portable/distribution_policy.json|Private hashes đúng; chỉ được phân phối nội bộ, public access/license chưa xác minh.|
|18|Video|NOT_APPLICABLE|Other team member|OUT OF SCOPE, không đánh dấu PASS.|

## Changes, risk and acceptance

UI: thêm persistence opt-in, code16–128chars theo scope, thumbs/correction SQLite riêng. Không sửa ground truth. Rủi ro plaintext chat: cần consent, ACL máy chủ và mã khó đoán; chưa phải multi-tenant production auth. Acceptance còn thiếu UI live.

Streaming: real HTTPX SSE, one slot/process, timeout/cancel/bounds, feature flag false. Direct Qwen ungrounded/operator-only, không giả stream text đã buffer. Acceptance RAG streaming chưa đạt.

Guardrails: query2000chars và loại source instructions trước packet/citations; có false positives/obfuscated bypass. Cần independent red-team/live OOD coverage.

CD: immutable GHCR digest, current successful mainCI, protected Environments/helper hash. Cần owner provision target/reviewers/ACL; live rollback chưa thử.

Benchmark/UAT/thesis phụ thuộc baseline kiểm soát, target/resource budget, người thật và bản luận văn/phê duyệt học thuật. Không thể thay bằng fixtures hay số liệu bịa. Xem reports chuyên đề và tiêu chí bước tiếp trong bảng.

## Bằng chứng

- R3-CI: [run46139451515](https://github.com/IAmNDTK1230/MLLOps-Food_data/actions/runs/46139451515), SHA db961723a24b0afc8af24ddae2a1fb02c8bf206e; GitHub API xác nhận source-security, python-quality, unit-regression, dbt-validation, docker-validation success. Không phải CI cho source mới chưa commit.
- R3-TEST: logs/review3/focused.xml:115passed/6.79s; regression-linux-final.xml:638passed/49skipped/41.92s. Có overlap, không cộng thành test độc lập.
- R3-BM25: INFERENCE_BENCHMARK.csv:6cases/18timed calls. Mean63.8034ms,median61.6370ms,P9581.6702ms,known-positive Recall@5=5/6.
- R3-MODEL: absa/relevance hashes khớp accepted distribution_policy; GGUF/ONNX tồn tại, không reload/retrain.
- R3-DOCKER:6Compose variants/8Dockerfiles static PASS; existing API image smoke isolated PASS.
- R3-LIVE: API/BI/Ordering/Qwen/Grafana200;2Prometheus targetsUP;42queries valid,13empty/4nonfinite.
- R3-LOAD: bounded tool prepared, no actual load data. R3-UAT:n=0. R3-THESIS:read-only DOCX inspection.

**Kết luận: BLOCKED đối với nghiệm thu toàn bộ Task3**, không production-ready. Thiếu RAG streaming live, paired benchmark, real CD deployment/rollback, load test, human UAT, thesis/plagiarism và public artifact permissions/access.

Không có commit/push, migrations/seeds, production order/review, cloud writes, xóa volume, sửa weights/indexes/portableZIP. Fixtures chỉ ghi temporary DB/evidence.

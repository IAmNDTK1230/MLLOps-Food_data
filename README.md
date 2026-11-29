# Foody Intelligence

Nền tảng demo phân tích đánh giá và doanh thu nhà hàng Việt Nam, kết hợp Ordering Web, kho dữ liệu và AI có kiểm chứng. Bản nộp ngày **29/11/2026** ưu tiên bảo toàn môi trường đang chạy; đây không phải xác nhận production readiness.

## Bài toán và phạm vi

Khách đặt món, theo dõi đơn và gửi phản hồi sau giao hàng. Người vận hành phân tích doanh thu, sentiment/aspect và bằng chứng đánh giá theo nhà hàng. Phân biệt dữ liệu vận hành, dữ liệu nghiên cứu có nhãn và kết quả model; không dùng đánh giá khách hàng live như nhãn huấn luyện/test tự động.

## Kiến trúc

```text
Ordering Web :8502 -> FastAPI -> PostgreSQL + transactional outbox
                                      |
                        Airflow -> immutable S3 events
                                      |
                    Snowflake RAW -> STAGING -> dbt MART
                                      |
Intelligence Web :8501 -> Sales / Cross Analysis / Review / RAG
      PhoBERT + relevance gate | BM25 + Dense/Hybrid | Qwen local
                         Prometheus -> Grafana
```

- Data Engineering: event ID/sequence ổn định, retry và idempotency, immutable S3 keys, kiểm tra linkage và cập nhật incremental có phạm vi.
- PostgreSQL: nguồn giao dịch canonical, lịch sử trạng thái và outbox trong transaction.
- Snowflake/dbt: analytics warehouse, staging và mart. Audit event tồn tại chưa đủ chứng minh RAW/mart đã nhận đúng dữ liệu.
- AI: PhoBERT ABSA/relevance, MiniLM ONNX embedding, BM25/Chroma và Qwen2.5-3B-Instruct Q4_K_M. Không tự tải phiên bản khác hoặc retrain.
- Sales/Cross: SQL đọc dữ liệu có giới hạn, kiểm chứng semantic/result và fallback được ghi rõ. Compiler/fallback thành công không phải độ chính xác SQL do Qwen sinh.
- UI: Streamlit BI và Ordering Web; Order Control dùng backend authorization, không đưa operator token ra URL/client.
- Monitoring: Prometheus scrape API/BI; Grafana chỉ giữ panel có mẫu thật tại thời điểm cleanup. Không biến telemetry thiếu thành0.

## Trạng thái thực tế của bản nộp

| Hạng mục | Source/test | Live |
|---|---|---|
| Ordering/review và demo hiện hữu | Đã có deployment trước đó |8 container hiện hữu được bảo toàn; lần nộp này không tạo đơn/review thử |
| Customer cancellation mới | PENDING/PREPARING, ownership, race/idempotency đã test cô lập |Chưa deploy; migration reason013 chưa áp production |
| System Health mới | Metadata/gate/UNKNOWN classification đã test |Chưa deploy image mới; live vẫn DEGRADED |
| Grafana cleanup | Canonical JSON được rút gọn |Xem xác minh thực tế trong tài liệu cleanup |
| Qwen dynamic SQL | Thử development có giới hạn |Chưa được chấp nhận generalization; opt-in vẫn tắt |
| Airflow/Snowflake recovery | Đã có kế hoạch batch4 event |BLOCKED chờ phê duyệt; DAG vẫn paused;5 event chờ |

Kết quả gốc Qwen0/40 và0/60 được giữ nguyên. Lượt v2 development đạt2/6 câu SQL được hỗ trợ; follow-up1/1 câu SQL nhưng chỉ xử lý đúng1/3 câu tổng thể. Không dùng các tỷ lệ này làm kết quả held-out độc lập. Xem [kết quả thật](docs/review3/QWEN_DYNAMIC_SQL_REEVALUATION.md), [nguyên nhân](docs/review3/QWEN_0_60_ROOT_CAUSE.md), [operational acceptance](docs/review3/FINAL_OPERATIONAL_ACCEPTANCE.md).

## Docker và đường dẫn demo

| Service | Vai trò / local URL |
|---|---|
| postgres |Canonical DB; không public port ra Internet |
| rag-backend |FastAPI, local `http://localhost:8000/health` |
| ordering-web |`http://localhost:8502` |
| streamlit |Intelligence `http://localhost:8501` |
| qwen |Local model server; không public |
| prometheus |`http://localhost:9090` |
| grafana |`http://localhost:3000` |
| airflow |Review/Sales scoped scheduler; scheduler-only không bảo đảm có web UI |

Không public PostgreSQL, API/admin, monitoring hoặc model server. Invitation code và operator token riêng biệt, chỉ lưu private environment.

## Cài đặt source và kiểm thử không cần weights

Python3.12, Git và Docker Desktop cho các kiểm tra Docker. Từ thư mục clone/source:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ci.txt
.\.venv\Scripts\python.exe -m ruff check src app dags scripts tests experiments/scripts
.\.venv\Scripts\python.exe -m compileall -q src app scripts
.\.venv\Scripts\python.exe -m scripts.ci.run_tests
```

Các test CI dùng fixture/mock, không tải model, không gọi cloud, không dùng production dataset. Test PostgreSQL integration cần DSN disposable được cho phép; không đặt DSN accepted vào biến test. Một suite Cross ngoài lựa chọn CI hiện thiếu fixture gốc và được ghi BLOCKED, không tạo dữ liệu giả để che lỗi.

## Environment và artifacts

- Dùng `.env.example` / `.env.demo.example` làm mẫu; tạo `.env.local` riêng khi có đủ quyền. Không commit/upload file env thật.
- AWS/Snowflake/W&B/Hugging Face credentials không nằm trong source package. Local mode không cần cloud credentials.
- [Model manifest](docs/submission/MODEL_MANIFEST.json): đường dẫn, byte size, SHA256 và source revision. Không kèm weights trong Git/source ZIP.
- [Dataset manifest](docs/submission/DATASET_MANIFEST.json): provenance/schema/hash; dữ liệu khách hàng, dump và index riêng tư không kèm gói nộp công khai.
- PhoBERT/relevance chỉ được nhóm cho phép phân phối nội bộ; quyền upstream vẫn áp dụng. Không suy ra quyền public từ xác nhận nội bộ.
- Bộ portable đã tồn tại được giữ nguyên. Link Drive chưa được xác thực thì không ghi là đã upload; xem SUBMISSION_INDEX đi kèm gói local.

Clone/source ZIP đủ để đọc code và chạy CI model-free, **không tự đủ để khởi động toàn bộ AI**. Cần artifact đúng manifest hoặc portable sanitized được chủ sở hữu cấp riêng. Xem [hướng dẫn cài](docs/submission/INSTALLATION_GUIDE.md).

## Chạy demo đang có / demo từ portable

Môi trường đã accepted: ưu tiên giữ nguyên container/volume. Không chạy setup/reset/reseed chỉ để trình diễn. Mở8502 để duyệt menu/cart và8501 để xem BI/review. Checkout/review live tạo dữ liệu thật nên chỉ thực hiện khi chủ sở hữu cho phép.

Máy mới: nhận riêng portable sanitized và kiểm tra SHA256; theo README_START_HERE của chính portable. Không dùng source ZIP thay cho model/dataset package. Các script setup có thể restore/seed/migrate nên không chạy trên DB accepted trong đợt submission.

Đối chiếu Compose mà không thay đổi dịch vụ:

```powershell
docker compose --env-file .env.demo --env-file .env.local -f docker-compose.yml -f docker-compose.devops.yml -f docker-compose.demo.yml -f docker-compose.airflow.yml config --quiet
```

Lệnh trên cần private env được chuẩn bị local; không gửi giá trị qua chat/log. Không bỏ phiếu approval recovery bằng cách tự unpause DAG.

## CI/CD

Workflow source hiện hữu có5 job: security, Python quality, model-free regression, dbt validation và Docker validation. Workflow Release chỉ manual dispatch, reviewed SHA và protected Environment; không tự deploy production. Workflows không sửa trong lần nộp này. Nhánh `submission/foody-20261129` không thuộc push-pattern CI hiện hữu; không coi kết quả CI cũ là CI mới của commit nộp. Trạng thái remote/commit được ghi trong SUBMISSION_INDEX ngoài archive sau push.

## Hạn chế và hồ sơ

- DAG paused,5 event77–81 chưa publish. Chỉ4 event77–80 thuộc kế hoạch recovery; review81 không được tự xử lý.
- Đơn40000 VND chưa thấy tại RAW/STAGING/audit; mart1803 ngày29/11 vẫn1 đơn/84592 so với PostgreSQL2/124592.
- Cancellation/health source mới chưa deploy; model SQL chưa đủ tin cậy với unsupported/ambiguous questions.
- Chưa có clean-machine/full-cloud acceptance mới; không tuyên bố full CD hoặc production readiness.
- Dữ liệu nghiên cứu và kết quả gốc được bảo toàn; held-out cũ đã dùng chẩn đoán, cần bộ độc lập mới trước kết luận generalization.

[Trạng thái nộp bài](docs/submission/FINAL_PROJECT_STATUS.md) · [Kiến trúc](docs/submission/PROJECT_ARCHITECTURE.md) · [Kiểm thử](docs/submission/TEST_SUMMARY.md) · [Hạn chế](docs/submission/KNOWN_LIMITATIONS.md) · [Artifact index](docs/submission/ARTIFACT_MANIFEST.md) · [Checklist](docs/submission/FINAL_SUBMISSION_CHECKLIST.md) · [Recovery chỉ khi được duyệt](docs/review3/OUTBOX_SNOWFLAKE_RECOVERY.md).

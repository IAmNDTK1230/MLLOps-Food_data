# Review3 — Câu trả lời bảo vệ

Đối chiếu nguyên văn17câu/yêu cầu phản biện kỹ thuật trong DOCX gốc. Trạng thái ngày2026-11-29; không tuyên bố production-ready. Slides/video ngoài phạm vi.

## 1. Vì sao nhóm lựa chọn khung công nghệ UI này (Streamlit/Gradio cho demo hoặc React/Next.js cho production)? Khả năng mở rộng và chịu tải của frontend khi có nhiều truy cập cùng lúc ra sao?

Nhóm em dùng Streamlit để tái sử dụng giao diện phân tích Python và demo nhanh. Chưa đo tải đồng thời tối đa nên không khẳng định khả năng production scale.

Bằng chứng: `src/ui; LOAD_STRESS_TEST_REPORT.md`.

## 2. Cơ chế Streaming response được xử lý như thế nào ở phía Backend API và hiển thị ở Frontend? Có gặp rủi ro mất kết nối hoặc tràn bộ nhớ đệm (buffer memory) không?

Nhóm em bổ sung Qwen SSE thật: HTTPX nhận content delta và Streamlit write_stream hiển thị, có timeout45s, frame/output bounds, một stream/process và cleanup khi hủy. RAG vẫn buffer để kiểm chứng citation; chưa nghiệm thu streaming RAG live.

Bằng chứng: `src/llm/streaming.py; src/ui/qwen_stream_view.py; tests/test_review3_features.py`.

## 3. Kỹ thuật Quantization hay Runtime Optimization mà nhóm áp dụng đã làm giảm bao nhiêu ms Latency và bao nhiêu MB/GB VRAM? Sự đánh đổi giữa tốc độ xử lý và độ chính xác (Accuracy/F1-score) là bao nhiêu %?

Nhóm em có QwenQ4_K_M và MiniLMONNX nhưng chưa có cặp baseline/optimized cùng điều kiện. Vì vậy chưa thể báo giảm ms/VRAM hay phần trăm đổi F1.

Bằng chứng: `MODEL_OPTIMIZATION_REPORT.md`.

## 4. Nhóm đo lường chỉ số Latency (ms/token hoặc FPS) trên hạ tầng phần cứng cụ thể nào (GPU/CPU model)? Số liệu này là đo trung bình qua bao nhiêu lượt thử nghiệm?

Nhóm em đo BM25 SQLite trên Ryzen7 6800H,6case,1warmup/case và3repeat/case,n18. Mean63.8034ms,median61.637ms,P9581.6702ms; đây không phải ms/token/FPS hay latency generation.

Bằng chứng: `INFERENCE_BENCHMARK.csv; scripts/review3/benchmark_readonly.py`.

## 5. Khi câu hỏi nằm ngoài cơ sở tri thức (Out-of-Domain), hệ thống xử lý như thế nào để ngăn chặn hiện tượng ảo giác (Hallucination) và từ chối trả lời đúng trích dẫn?

Nhóm em giới hạn nguồn theo nhà hàng/phạm vi, kiểm chứng claim/citation và trả thiếu bằng chứng hoặc extractive fallback khi không đủ hỗ trợ. Chưa chứng minh từ chối mọi dạng OOD; không xem citation tồn tại là đủ bảo đảm đúng.

Bằng chứng: `src/rag_v3/evidence.py; service.py; RAG_GUARDRAILS_REPORT.md`.

## 6. Nhóm đã thử nghiệm các kịch bản tấn công Prompt Injection hoặc Jailbreak chưa? Lớp Guardrails của nhóm hoạt động theo cơ chế nào?

Nhóm em chạy fixture prompt/source injection, role spoof, secret-exfiltration patterns và loại nguồn không an toàn trước packet. RegexNFKC là lớp bổ sung có thể bị bypass; chưa có live model red-team toàn diện.

Bằng chứng: `src/security/review_content.py; tests/test_review3_features.py; RAG_SECURITY_TEST_RESULTS.json`.

## 7. Hội đồng muốn xem trực tiếp lịch sử chạy Deployment trên GitHub Actions/GitLab CI. Lô ppp hãy giải thích các bước trong workflow khi có một commit mới vào nhánh main.

Nhóm em có lịch sửCI thật5/5 ở db961723, run46139451515. Workflow CD mới kiểm tra successful current-mainCI, publish digest qua approval rồi gọi helper trên runner riêng; target/rollback chưa chạy nên chưa thể trình diễn lịch sử deployment thành công.

Bằng chứng: `CICD_AUDIT.md; CICD_DEPLOYMENT_EVIDENCE.md`.

## 8. Nếu một máy sạch clone repository của nhóm về và chạy lệnh docker-compose up, hệ thống có khởi chạy thành công ngay lập tức không? Có phụ thuộc vào đường dẫn tuyệt đối hay môi trường cá nhân của các bạn không?

Nhóm em chưa claim máy sạch clone là chạy ngay: weights/data/private settings được cấp riêng và kiểm checksum. Compose6variants hợp lệ nhưng clean-machine chưa chạy; các đường dẫn demo dùng relative mounts.

Bằng chứng: `DOCKER_REPRODUCIBILITY_REPORT.md; ARTIFACT_HANDOVER_CHECKLIST.md`.

## 9. Các dịch vụ container giao tiếp với nhau qua giao thức nào (REST API, gRPC, WebSocket)? Khi một dịch vụ như Vector Database bị nghẽn, các dịch vụ còn lại xử lý rủi ro ra sao?

Nhóm em dùng browserWebSocket tới Streamlit, REST tới backend/Qwen và serviceDNS nội bộ; Chroma embedded/BM25 là mounted store, không phải standalonevectorserver. Có lỗi thiếu index/model trả trạng thái không sẵn sàng/fallback phù hợp; chưa đo nghẽn vector dưới tải.

Bằng chứng: `docker-compose.yml; src/rag_v3; DOCKER_REPRODUCIBILITY_REPORT.md`.

## 10. Nhóm theo dõi chỉ số tài nguyên và chi phí sử dụng Token bằng công cụ nào? Hãy trình diễn Dashboard giám sát thực tế.

Nhóm em dùng Prometheus/Grafana; lần này2targetsUP và42PromQL không lỗi,13empty/4nonfinite. Token local là compute usage, không phải hóa đơnAPI; RAG/LLM histogram hiện chưa có observations, GPUseriesabsent.

Bằng chứng: `MONITORING_EVIDENCE.md; devops; logs/review3/promql-results.json`.

## 11. Hệ thống của nhóm chịu được tối đa bao nhiêu người dùng đồng thời (Concurrent Users) trước khi thời gian phản hồi vượt ngưỡng chấp nhận được hoặc bị sập?

Nhóm em chưa có load test trên target cô lập nên chưa xác định concurrentusers tối đa. Kịch bảnk6 bounded đã chuẩn bị nhưng chưa chạy; không dùng sốVU cấu hình làm năng lực đo được.

Bằng chứng: `LOAD_STRESS_TEST_REPORT.md; scripts/review3/load.js`.

## 12. Chỉ số RPS (Requests Per Second) lớn nhất mà API Backend xử lý thành công là bao nhiêu? Tỷ lệ lỗi (Failure Rate) khi đẩy tải lên đỉnh điểm là bao nhiêu %?

Nhóm em chưa đo peakRPS/failurerate nên không có số liệu hợp lệ để trả lời. Cần staged load cùng SLA và resource sampling trên target được duyệt, không đẩy tải demo chung.

Bằng chứng: `LOAD_TEST_RESULTS.csv; LOAD_STRESS_TEST_REPORT.md`.

## 13. Khảo sát UAT của nhóm được thực hiện trên bao nhiêu người dùng? Điểm số SUS/CSAT đạt được là bao nhiêu và điểm yếu lớn nhất mà người dùng phản hồi là gì?

Nhóm em chưa thu thập phiếu người dùng thật được xác minh, n0, chưa có SUS/CSAT hay điểm yếu thực nghiệm. Đã chuẩn bị tasks/questionnaire và công thức tính, không tạo survey giả.

Bằng chứng: `UAT_TEST_PLAN.md; UAT_QUESTIONNAIRE.md; UAT_RESULTS.md`.

## 14. Trích dẫn tài liệu tham khảo trong quyển báo cáo có nhất quán theo chuẩn IEEE/APA không? Các công trình nghiên cứu được dùng làm Baseline ở Task 1 và Task 2 đã được trích dẫn đầy đủ chưa?

Nhóm em tìm được draft có references nhưng style đang cần chuẩn hóa và đối chiếu intext với bibliography. Chưa chứng nhận đủ baselineTask1/2 references hoặc nhất quánIEEE/APA.

Bằng chứng: `THESIS_AND_REFERENCES_AUDIT.md`.

## 15. Kết quả kiểm tra đạo văn (Plagiarism check) của quyển báo cáo là bao nhiêu %? Nhóm có đảm bảo tính nguyên bản của các đoạn văn phân tích không?

Nhóm em chưa có báo cáo kiểm tra đạo văn chính thức nên không có phần trăm để công bố. Cần kết quả công cụ được trường chấp nhận; đọc file không thể chứng minh tỷ lệ nguyên bản.

Bằng chứng: `THESIS_AND_REFERENCES_AUDIT.md`.

## 16. Sơ đồ kiến trúc phần mềm và Database Schema ở Chương 3 có khớp hoàn toàn với mã nguồn triển khai thực tế được trình bày ở Chương 5 không?

Nhóm em chưa xác minh mọi sơ đồ/schema của bản luận văn khớp mã hiện tại. Cần owner chọn draft chính thức và cập nhật embeddedChroma,PGoutbox,reviewfeedback và gatedcloud theo code, không vẽ deployment chưa thực hiện.

Bằng chứng: `THESIS_AND_REFERENCES_AUDIT.md; docker-compose.yml; src/ordering`.

## 17. Mã nguồn và Model Checkpoint của nhóm đã được đóng gói đầy đủ chưa? Người ngoài có thể tự clone repository và chạy lại đúng kết quả thực nghiệm mà nhóm đã báo cáo không?

Nhóm em bảo toàn source,models/manifests và package đã chấp nhận,2privatehash khớp. Clone-only không có dữ liệu/weights; quyền hiện tại cho PhoBERT/relevance là phân phối nội bộ, public artifact access và clean-machine tái lập chưa đủ bằng chứng.

Bằng chứng: `ARTIFACT_HANDOVER_CHECKLIST.md; config/portable/distribution_policy.json`.

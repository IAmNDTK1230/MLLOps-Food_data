# Foody Intelligence — Hướng dẫn kiểm tra và chuẩn bị GitHub

Ngày 2026-11-25. **BLOCKED_FIXES_REMAIN — chưa được xác nhận sẵn sàng push.**

Thư mục hiện tại là bản giải nén, không có .git, remote hoặc branch đã xác minh. Không chạy git init để tạo lịch sử thay thế. Cần cung cấp checkout gốc, so sánh thay đổi chưa commit của checkout đó với source hiện tại và hòa giải từng thay đổi trước khi áp dụng. Không sao chép .git, credential, dataset hoặc model để giả lập một repository hợp lệ.

## Lệnh kiểm tra an toàn trong thư mục hiện tại

```powershell
Set-Location '<LOCAL_PATH>
$py = (Resolve-Path '.venv-ci/Scripts/python.exe').Path
& $py -m pip check
& $py -m ruff check src app dags scripts tests experiments/scripts
& $py -m scripts.ci.compile_configs
& $py -m scripts.ci.run_tests
& $py -m scripts.ci.parse_dbt
& $py -m scripts.ci.parse_dbt --action compile --project dbt_foody/foody_analytics
& $py -m scripts.ci.dbt_contracts
& $py -m scripts.ci.compose_matrix
& $py scripts/ci/commit_guard.py
& $py scripts/ci/commit_guard.py --history
# Exit 2 của bước cuối là BLOCKED khi thiếu .git; không phải lịch sử sạch.
```

Không tự khởi động/reset Docker hoặc chạy toàn bộ model stack để làm kiểm tra này PASS. Build/smoke image đang SKIPPED vì Engine không khả dụng. Có 22 sự kiện telemetry phát sinh từ thử nghiệm trước khi bổ sung guard SQLite; chúng được giữ nguyên để chủ dự án xem xét. Không tự DELETE hay phục hồi ledger khi thiếu baseline ban đầu.

## Khi đã có checkout gốc thật

Trước tiên chỉ chạy lệnh đọc dưới đây trong checkout đã xác minh. Dừng nếu thiếu .git, nếu scanner phát hiện secret, nếu history nông/chưa fetch đủ hoặc nếu còn gate FAIL. Không in remote có token vào log/chat.

```powershell
if (-not (Test-Path -LiteralPath '.git')) { throw 'Chưa có Git checkout gốc; dừng tại đây.' }
git rev-parse --show-toplevel
git status --short
git branch --show-current
git ls-files
$origin = git config --get remote.origin.url
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($origin)) { throw 'Chưa xác minh origin.' }
if ($origin -match '://[^/]*@') { throw 'Remote chứa credential; không in ra màn hình.' }
Write-Output $origin
git diff --cached --stat
& $py scripts/ci/commit_guard.py --staged --history
if ($LASTEXITCODE -ne 0) { throw 'Gate chưa PASS; không commit/push.' }
git diff --check
```

Chỉ sau khi checkout, source diff, toàn bộ checks và sự cố telemetry được chủ dự án xem xét, mới lập feature branch, stage source đã duyệt, kiểm tra staged diff bằng scanner, commit rồi push và mở PR. Báo cáo hiện tại chưa cho phép cung cấp một block commit/push như thể sẵn sàng chạy: remote/branch gốc chưa biết và kiểm tra hosted CI chưa thực hiện. Không force-push, rewrite lịch sử, merge hoặc triển khai tự động.

Nếu tìm thấy credential trong lịch sử thật: dừng, ghi provider/file/object ID nhưng không ghi giá trị, thu hồi/đổi credential ngay và lập kế hoạch xử lý lịch sử riêng có phê duyệt. Không tự xóa ref hoặc dùng filter-repo.

CI local PASS không đồng nghĩa Release Ready, Deployment Approved hoặc Cloud Acceptance PASS. GitHub Environments và branch protection vẫn cần admin cấu hình/xác minh trước khi cho phép deployment thực tế. Xem FINAL_GIT_PRECOMMIT_AUDIT.md và CI_CD_ACCEPTANCE_REPORT.md để biết exit code/bằng chứng thực tế.

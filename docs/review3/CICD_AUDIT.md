# CI/CD audit

Base db961723a24b0afc8af24ddae2a1fb02c8bf206e. Genuine checkout feature branch sạch, chưa sửa. Remote main65eadd438885bf0ca0732431c2f661e49a116d2d. [Hosted CI](https://github.com/IAmNDTK1230/MLLOps-Food_data/actions/runs/46139451515):5jobs success, đã đọc GitHub API. Chưa có CI cho additions chưa commit.

Existing checkout ci.yml có push/PR, model-free tests, cloud guards. MAIN_ROOT extraction có CI helpers cũ hơn; đã phục hồi empty-catalog offline compile và assertion Vietnamese success banner từ accepted checkout, không thay dbt models.

New review3-deploy.yml mặc định disabled:
- trusted successful workflow_run push main hoặc manual main, exact40SHA/latestoriginmain + ci.yml success check;
- contents/actions read ở authorization; packages write chỉ GHCR publish job; pinned actions;
- image@sha256, concurrency cancel=false;
- protected foody-release rồi foody-demo;
- privileged Windows runner không checkout source/PR code, gọi preinstalled helper pin SHA256.

Giữ nguyên genuine manual-only release.yml. New CD cần cả FOODY_REVIEW3_CD_ENABLED=true và FOODY_RELEASE_ENABLED=true; chưa bật. Owner phải cấu hình required reviewers, prevent self-review/bypass, main-only restrictions; runner Windows X64 labelfoody-review3, Docker, GHCR read credentials nếu private. Vars: FOODY_DEPLOY_ROOT, FOODY_DEPLOY_HELPER, FOODY_DEPLOY_HELPER_SHA256. Helper/config ở owner-controlled path, runner không được ghi; private env chỉ trên target.

Actionlint1.7.7 syntax PASS với explicit .github/actionlint.yaml; shellcheck/pyflakes chưa chạy. PS5.1 parser PASS. Real CD/rollback BLOCKED chưa provision/execute target. Không sửa GitHub vars/environments, không publish/deploy/push/merge.

Security:40source/doc/config candidates,962genuine tracked files and1176reachable history blobs scanned;0findings. Fetched refs only, not a guarantee for unreachable/unfetched history. Genuine checkout/index/history unchanged.

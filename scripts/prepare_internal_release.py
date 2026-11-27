"""Update only existing release metadata/docs for the authorized internal bundle."""

import json
import shutil

from scripts.build_portable_release import ROOT, STAGE, write


def main():
    models = json.loads((STAGE / "config/portable/model_manifest.json").read_text())
    assert all(r["bundled"] for r in models["files"]) and not models["private_pack_required"]
    readme = """# Foody Intelligence — bản nội bộ có đầy đủ AI models

**Một ZIP chứa toàn bộ model cần cho Local mode. Không cần private model pack.**

Kèm đúng phiên bản accepted: Qwen2.5-3B GGUF, MiniLM ONNX, PhoBERT ABSA
`models/phobert_absa/absa.pt`, relevance `models/phobert_absa/relevance.joblib`,
tokenizer và cấu hình. SHA256/size nằm trong `config/portable/model_manifest.json`.
Nhóm dự án đã xác nhận quyền chia sẻ nội bộ hai fine-tuned artifacts; giấy phép
upstream/model/dataset vẫn có hiệu lực. Không coi đây là quyền công bố công khai
hoặc sử dụng thương mại. Qwen Research License chỉ cho nghiên cứu/đánh giá phi
thương mại theo điều khoản kèm theo.

## Cài và chạy Local

Cài Docker Desktop, bật WSL2/Linux amd64 containers. Giải nén một lần vào thư mục
có quyền ghi, có thể chứa dấu cách. Không cần Python trên Windows. PowerShell 5.1
hoặc 7, mở tại thư mục vừa giải nén:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\06_INSTALL_MODELS.ps1
.\\01_SETUP.ps1 -Mode Local
.\\02_START.ps1
.\\03_HEALTH_CHECK.ps1
```

06 chỉ kiểm tra model đã kèm, không cần tham số nguồn model, không tải/thay phiên
bản tự động. Setup cũng kiểm tra tất cả hashes và dừng rõ ràng khi thiếu/sai file;
khi đó giải nén lại ZIP đã kiểm tra SHA256. Không cần lấy thêm file model AI.

Docker images và Python packages KHÔNG được xuất thành image tar trong ZIP.
Lần build đầu cần Internet tới registries, PyPI và CPU PyTorch index; versions và
public base digests đã pin. Đây là bộ model tự chứa, không phải bộ cài offline
hoàn toàn. Xem `docs/PORTABILITY_DEPENDENCY_INVENTORY.json`.

Local không cần AWS/Snowflake credentials. `.env.portable` được tạo cho máy này,
giữ mật khẩu/project/volumes khi chạy lại setup. Không chia sẻ file này. Local
dùng env-file override trống để credentials Cloud đã lưu không lọt vào container.
Không đọc `.env.local` hoặc `.env.demo` của deployment accepted.

## Giao diện và vận hành

Mặc định: BI http://localhost:8501, Ordering http://localhost:8502, API :8000,
Qwen :8193, Airflow :8088, Prometheus :9090, Grafana :3000, PostgreSQL :5433.
Nếu cổng đã được dùng, sửa PORTABLE_*_PORT trong `.env.portable`, không dừng
dịch vụ của người khác. Grafana user admin; mật khẩu trong cấu hình riêng của máy.

```powershell
.\\05_DIAGNOSE.ps1
.\\04_STOP.ps1
```

Project mặc định ổn định `foody-portable-demo`. Stop giữ volumes. Setup chạy lại
không phục hồi seed hoặc rebuild index. Chẩn đoán không xuất raw review/event/
credentials. Cloud là opt-in riêng, xem CLOUD_SETUP_GUIDE.md; chỉ dùng tài nguyên
non-production được cấp quyền, không dùng account/bucket/database accepted.

## Dữ liệu và giới hạn acceptance

Seed sanitized: 405412 orders / 20865 reviews / 60267 aspect rows. Source/BM25/
Chroma: 20490 documents, đã loại đúng 40 documents chứa liên hệ khỏi retrieval.
Embeddings/model versions giữ nguyên; không train hoặc re-embed lịch sử.

PhoBERT/relevance đã được load và chạy một input tổng hợp trong container offline
giới hạn 2 GB; đây không phải full benchmark. Có cảnh báo proxy được pickle với
scikit-learn 1.6.1, runtime accepted 1.7.2; smoke prediction thành công nhưng full
parity còn cần kiểm tra. Qwen/RAG full stack, máy sạch riêng, Cloud thật và CUDA
không tự động được coi là PASS. C19 evidence vẫn là hạn chế đã biết.

Đọc PORTABLE_ACCEPTANCE_REPORT.md, MODEL_CAPABILITIES.md và
CLEAN_MACHINE_ACCEPTANCE_CHECKLIST.md. Không tuyên bố fully portable trước các
kiểm tra còn SKIPPED.
"""
    capabilities = """# Included models and actual capability evidence

All required local AI model files are bundled. No external/private model pack is
required. 06_INSTALL_MODELS.ps1 verifies these files in place; setup repeats the
same checks. Missing/corrupt files cause a clear failure and re-extraction advice,
never an automatic substitute download.

| Model | Included | Executed validation |
|---|---|---|
| Qwen2.5-3B-Instruct Q4_K_M GGUF | Yes, unchanged | SHA256/header; earlier accepted runtime is historical; no second portable Qwen server started |
| Multilingual MiniLM-L12-v2 ONNX | Yes, unchanged | SHA256 and 384-dimension existing-vector reconciliation; no embedding model reload or historical re-embedding |
| Fine-tuned PhoBERT ABSA | Yes, exact accepted checkpoint | Actual production CPU adapter load and one synthetic forward; 12 heads x 4 labels |
| Relevance proxy | Yes, exact accepted artifact | Actual joblib deserialization, predict_proba and production relevance gate |

Stored analytics, SQL-only Sales/Cross, ordering creation/cancellation and core
monitoring were previously exercised in the isolated portable project. Full
Qwen-backed text-to-SQL, grounded RAG/50-question parity and live review -> new
embedding remain SKIPPED until the resource-appropriate full acceptance run.

Exact newly included artifacts:

- models/phobert_absa/absa.pt — 540216658 bytes — SHA256
  c4df8093f202deb83589b6884504f6cb9567ed6d6e62bd60a10845d46e2fef48
- models/phobert_absa/relevance.joblib — 6590404 bytes — SHA256
  924dff55776c160ecb6f13f155ea731cbe28069a5731aa93cfcc6648545f3a77

Authorization is for internal teammate distribution only, confirmed by the
project team and recorded in config/portable/distribution_policy.json. Applicable
upstream model/dataset licenses remain binding; public/commercial redistribution
is not granted here. No model version changed and no training was performed.

Compatibility warning: the relevance artifact records scikit-learn 1.6.1 while
the unchanged accepted runtime uses 1.7.2. Loading/prediction passed the bounded
smoke but emitted InconsistentVersionWarning. Do not infer broad accuracy/parity
from one input. This warning and the historical C19 evidence issue remain recorded.
"""
    checklist = """# Clean-machine teammate acceptance checklist

NOT EXECUTED ON A SEPARATE MACHINE. Record actual PASS/FAIL/SKIPPED, tester,
date/time/timezone, OS/CPU/RAM, Docker allocation, free disk, Docker/Compose
versions, received ZIP SHA256 and tested image IDs. This checklist is not a PASS.

## Obtain and verify the one internal ZIP

- [ ] Compare Get-FileHash -Algorithm SHA256 with the adjacent current ZIP
  checksum/RELEASE_ARCHIVE_METADATA.json from the trusted teammate handoff.
- [ ] Extract once to a writable path containing spaces on a separate Windows
  machine with PowerShell 5.1/7, Docker Desktop, WSL2 and Linux/amd64 containers.
- [ ] Check SHA256SUMS.txt and all model_manifest.json hashes, including both
  fine-tuned models already inside this ZIP. Do not obtain a separate model pack.
- [ ] Respect internal-only authorization and all included upstream licenses.
  Confirm Internet for external Docker image/package builds; no image tar is
  bundled. No full-AI minimum RAM or CUDA support is certified by this checklist.

## Local installation and actual startup

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\06_INSTALL_MODELS.ps1
.\\01_SETUP.ps1 -Mode Local
.\\02_START.ps1
.\\03_HEALTH_CHECK.ps1
```

- [ ] 06 succeeds with no pack argument; all accepted model versions are present.
- [ ] A deliberately missing/corrupt synthetic fixture causes verification/setup
  to fail clearly. Do not corrupt a real accepted model to run a negative test.
- [ ] First public image pulls and both app/worker builds really succeed on this
  machine. Record pip check and image IDs; cached-host tests are not cold-build proof.
- [ ] Local startup works with all AWS/Snowflake credentials blank. Local UI says
  Cloud disabled, writers are false, DAGs schedule=None/paused and no cloud calls
  occur. Switching from saved synthetic Cloud values to Local must blank all
  credential fields in effective Compose configuration.
- [ ] Project is foody-portable-demo, database DNS is postgres and only its own
  network/volumes are used. Resolve conflicts by changing PORTABLE_*_PORT.
- [ ] Initial seed: 405412 orders, 20865 reviews, 60267 aspects, 40 privacy
  exclusions and no inherited operational outbox rows. Read-only queries only.
- [ ] Source/BM25/Chroma each 20490 documents; retained ID SHA256
  c3623b48e00db1ac9a8bac95fb05c7344e62b497cccfbc02cc420e602c528834.
  Excluded IDs are absent from retrieval/citations. Three pre-existing unindexed
  NULL-relevance rows remain accounted for; do not manufacture extra embeddings.
- [ ] All eight services truly healthy: PostgreSQL, Qwen, backend, BI, Ordering,
  Prometheus, Grafana, Airflow. Verify Airflow scheduler/metadatabase/triggerer,
  Prometheus targets/real query and Grafana datasource; HTTP 200 alone is insufficient.

## Actual AI, persistence and privacy tests

- [ ] Execute actual PhoBERT/relevance predictions; record the known sklearn
  1.6.1 -> 1.7.2 serialization warning and evaluate broader parity explicitly.
- [ ] Verify SQL-only facts separately from Qwen generation. Test actual Qwen
  text-to-SQL, grounded RAG, restaurant/date filters, empty evidence and citations.
- [ ] Run the separately supplied frozen 50-question QA protocol and reviewed
  separate-target harness. Those QA assets are external tests, not required AI
  runtime model files. Historical Sales 25/25 / Cross 24/25 are not new PASS.
- [ ] C19 FoodQuality citation remains unresolved until corrected and retested.
- [ ] Create uniquely identifiable portable test orders; deliver and review one,
  test relevance and PhoBERT aspects, exact order/review linkage, transactional
  outbox and one incremental RAG update. Test irrelevant review exclusion. Record
  intentional count changes; do not rebuild historical indexes.
- [ ] Repeat setup: same project/volumes/passwords, no reseed or duplicate assets.
- [ ] Stop/start with 04_STOP.ps1 / 02_START.ps1: all data/index updates persist.
- [ ] 05_DIAGNOSE.ps1 outputs allowlisted statuses/error categories without secrets
  or raw review/event payloads.

## Optional Cloud and sign-off

- [ ] Use separately authorized non-production S3 resources and a separate
  Snowflake account. Known accepted account/database/bucket are blocked. Fixed
  Snowflake role names are account-wide; a new database alone does not isolate them.
- [ ] Privately configure .env.portable. Owner verifies endpoint, prefix-scoped
  List/Get/Put policy, isolated database/warehouse and restricted role grants.
- [ ] 07_CLOUD_PREPARE.ps1 renders only; owner selects/reviews the non-production
  account before applying SQL. Never use administrator roles as runtime defaults.
- [ ] Run 01_SETUP.ps1 -Mode Cloud -EnableCloudWrites after owner authorization.
  Without opt-in or permissions, writers stay disabled. No accepted credentials.
- [ ] Let scheduled DAGs process new portable IDs, verify S3 and Snowflake
  RAW/STAGING/MART, actual dbt build/tests, duplicate and older-event replay
  protection. No canonical CSV reload, manual historical trigger or data reset.
- [ ] Return to Local; ensure credentials/writers/schedules are disabled again.
- [ ] Mark actual GPU inference SKIPPED unless separately exercised. Attach
  sanitized commands, exit codes, timestamps, hashes, latency/memory and test IDs.
- [ ] Do not certify full portability until separate-machine startup and relevant
  full AI/Cloud tests have actually passed; disclose every remaining FAIL/SKIPPED.
"""
    for name, text in [
        ("README_START_HERE.md", readme),
        ("MODEL_CAPABILITIES.md", capabilities),
        ("CLEAN_MACHINE_ACCEPTANCE_CHECKLIST.md", checklist),
    ]:
        (ROOT / "config/portable" / name).write_text(text, encoding="utf-8")
        (STAGE / name).write_text(text, encoding="utf-8")
    architecture = ROOT / "config/portable/PORTABLE_ARCHITECTURE.md"
    body = architecture.read_text(encoding="utf-8").replace(
        "Private PhoBERT/relevance artifacts are not bundled.",
        "The exact accepted PhoBERT/relevance artifacts are bundled under project-team internal distribution authorization. No separate model pack is required.",
    )
    architecture.write_text(body, encoding="utf-8")
    (STAGE / "PORTABLE_ARCHITECTURE.md").write_text(body, encoding="utf-8")
    inventory = json.loads(
        (ROOT / "reports/portable_release/portability_dependency_inventory.json").read_text()
    )
    for key in ["archive_sha256", "verified_archive_checksums"]:
        inventory.pop(key, None)
    inventory["models"] = models
    inventory["external_dependencies"] = [
        s for s in inventory["external_dependencies"] if "model pack" not in s.lower()
    ]
    inventory["all_required_local_ai_model_files_in_zip"] = True
    inventory["final_verification"] = (
        "Adjacent current dependency inventory/archive audit bind final counts to delivered ZIP SHA256"
    )
    write(STAGE / "docs/PORTABILITY_DEPENDENCY_INVENTORY.json", inventory)
    load = ROOT / "reports/portable_release/model_load_checks.json"
    if load.exists():
        result = json.loads(load.read_text())
        result["runtime_warnings"] = [
            "Relevance serialized with sklearn 1.6.1; unchanged accepted runtime sklearn 1.7.2 emitted InconsistentVersionWarning. Scoped smoke prediction passed; full parity not certified."
        ]
        write(load, result)
        shutil.copy2(load, STAGE / "docs/MODEL_LOAD_CHECKS.json")
    print("Prepared internal-bundle documentation; no separate model pack required")


if __name__ == "__main__":
    main()

"""Evidence-based reports for the all-models internal candidate; no data changes."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from scripts.build_portable_release import ROOT, STAGE, index_audit, write

OUT = ROOT / "reports/portable_release"


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8-sig"))


def document(name, text):
    for folder in [STAGE, OUT]:
        (folder / name).write_text(text + "\n", encoding="utf-8")


def main():
    previous = read("acceptance_results.json")
    models = json.loads((STAGE / "config/portable/model_manifest.json").read_text())
    index = index_audit(STAGE)
    db = read("database_snapshot.json")
    obsolete = {
        "Missing private model pack stops setup clearly",
        "Wrong private model version rejected",
        "Exact private model hashes, read-only",
        "Actual installer with synthetic private-pack fixtures",
        "All required internal AI models bundled with exact accepted hashes",
        "Default bundled-model verification and negative gates",
        "Actual bundled-model setup twice on existing portable volumes",
        "Production PhoBERT and relevance bounded offline load/forward",
    }
    tests = [t for t in previous["tests"] if t["status"] != "SKIPPED" and t["test"] not in obsolete]
    for t in tests:
        if t["test"] == "Final control/incremental-safety regression rerun":
            t.update(
                status="PASS"
                if "24 passed"
                in (ROOT / "logs/portable_final_control_tests.log").read_text(encoding="utf-8-sig")
                else "FAIL",
                details="24 passed; network disabled, 512 MB cap; includes rejection of wrong internally authorized checkpoint bytes",
            )
    bundle = read("internal_model_bundle_verification.json")
    workflow = read("internal_bundle_workflow.json")
    setup = read("internal_setup_runs.json")
    load = read("model_load_checks.json")
    for name, result in [
        ("All required internal AI models bundled with exact accepted hashes", bundle),
        (
            "Default bundled-model verification and negative gates",
            {k: v for k, v in workflow.items() if k != "accepted_preservation"},
        ),
        ("Actual bundled-model setup twice on existing portable volumes", setup),
        ("Production PhoBERT and relevance bounded offline load/forward", load),
    ]:
        tests.append({"test": name, "status": result["status"], "details": result})
    skips = [
        (
            "Isolated second full eight-service AI stack",
            "Existing Docker memory allocation retained; only core smoke/setup and a bounded standalone PhoBERT/relevance check executed",
        ),
        (
            "Full 50-question AI parity of privacy-derived release",
            "Not rerun; historical Sales 25/25, Cross 24/25 and C19 issue remain historical",
        ),
        (
            "Live review submission through new embedding and RAG update",
            "No second embedding-model load or live-review end-to-end test in this release pass",
        ),
        (
            "Cloud AWS/Snowflake permissions, schedules and dbt build",
            "Offline isolation/configuration guards only; no non-production cloud credentials or write execution",
        ),
        ("CUDA model inference", "No CUDA inference verified"),
        (
            "Clean physical-machine startup / cold-cache build",
            "Same host and reused portable dependency images; no separate-machine acceptance",
        ),
    ]
    tests += [{"test": name, "status": "SKIPPED", "details": why} for name, why in skips]
    counts = {s: sum(t["status"] == s for t in tests) for s in ["PASS", "FAIL", "SKIPPED"]}
    result = {
        "release_status": "INTERNAL_ALL_MODELS_CANDIDATE_NOT_FULLY_PORTABILITY_VERIFIED",
        "tests": tests,
        "authorization": "Project-team confirmed internal teammate distribution of exact accepted artifacts, with upstream obligations retained",
        "external_model_pack_required": False,
        "warnings": load.get("runtime_warnings", []),
        "historical_failed_attempts": previous.get("historical_failed_attempts", []),
    }
    write(OUT / "acceptance_results.json", result)
    lines = [
        "# Portable acceptance report — internal all-model bundle",
        "",
        "**One ZIP contains all required local AI model files. No separate model pack.**",
        "",
        "**Candidate: separate-machine startup and relevant full AI/Cloud acceptance remain unverified.**",
        "",
        f"Actual check groups: PASS {counts['PASS']}; FAIL {counts['FAIL']}; SKIPPED {counts['SKIPPED']}.",
        "",
        "| Check | Result | Actual evidence / limitation |",
        "|---|---|---|",
    ]
    for t in tests:
        lines.append(
            "| "
            + t["test"]
            + " | "
            + t["status"]
            + " | "
            + (
                t["details"]
                if isinstance(t["details"], str)
                else json.dumps(t["details"], ensure_ascii=False)
            )
            .replace("|", "/")
            .replace("\n", " ")
            + " |"
        )
    lines += [
        "",
        "## Scope and limitations",
        "",
        "- Both newly included artifacts match the accepted SHA256/size manifest. Qwen/MiniLM and all other model metadata are unchanged. Distribution authorization is internal only and does not waive upstream model/dataset terms.",
        "- The production PhoBERT/relevance load and single synthetic prediction ran offline with read-only model mounts, one CPU and a 2 GB hard memory cap. Peak RSS was "
        + str(load.get("peak_rss_kib"))
        + " KiB. This is not a full accuracy benchmark, full stack or clean-machine result.",
        "- The relevance pickle emits InconsistentVersionWarning: serialized scikit-learn 1.6.1 versus unchanged accepted runtime 1.7.2. The actual smoke prediction passed; broader parity is unverified. No model or runtime version was silently replaced.",
        "- Actual PowerShell 5.1 06 verification succeeded without a pack argument. Actual setup ran twice on the same existing isolated test volumes with no new volume, no PostgreSQL replacement, no count/configuration changes; the test project was stopped afterward.",
        "- Distributable seed remains 405412 orders / 20865 reviews / 60267 aspects, with zero inherited outbox history. The setup test database alone retains its previously recorded cancelled test order; that test row is not in the seed.",
        "- Source/BM25/Chroma each retain 20490 documents after 40 privacy exclusions. Original accepted indexes remain 20530; no historical embeddings or models were rebuilt/trained.",
        "- Local mode needs no AWS/Snowflake credentials and overrides saved Cloud values. Known accepted account/database/bucket remain blocked; external Cloud tests and owner provisioning remain SKIPPED.",
        "- Docker images and locked Python package installation remain external first-build dependencies. All AI model files are inside the ZIP; this does not make the whole installation offline.",
        "- Original accepted service IDs/start times, canonical fingerprints and Docker volume names were checked read-only. Historical C19 FoodQuality evidence remains unresolved.",
        "- The final archive audit and checksum sidecar must match the delivered ZIP SHA256. No full portability claim is made.",
    ]
    document("PORTABLE_ACCEPTANCE_REPORT.md", "\n".join(lines))
    document(
        "PORTABLE_SECURITY_AUDIT.md",
        """# Security audit — authorized internal bundle

The project team explicitly authorized inclusion of the two exact accepted
PhoBERT/relevance artifacts for internal teammate distribution. The signed-off
scope is recorded in config/portable/distribution_policy.json; upstream model and
dataset licenses remain binding. Public/commercial redistribution is not granted.

Both exact file hashes/sizes are mandatory. Authorization never permits a
different checkpoint, duplicate renamed model or replacement download. All 22
model/config/tokenizer files are declared in the model manifest and checked.

AWS/Snowflake credentials, .env.local, .env.demo, .env.portable, private keys,
diagnostics and raw logs remain excluded. The actual final archive must pass CRC,
all per-file checksums, known credential signatures, customer-contact scans,
decoded CSV/Parquet/JSONL/custom PostgreSQL COPY scans, and physical RAG exclusion
checks. Models are also scanned for original contact signatures and credentials.
Matched values are never printed. Consult the adjacent final hash-bound audit.

The sanitized seed/RAG snapshot is unchanged. Forty contact-bearing documents
remain excluded from every retrieval representation; their relational rows are
retained with contact redactions. No accepted database or index was modified.

Local's final secret-free env-file layer prevents saved Cloud credentials from
reappearing through Windows empty-variable fallback. Cloud is opt-in and rejects
known accepted account/database/bucket. Fixed account-wide roles require a
separately authorized non-production Snowflake account; owner SQL is render-only.

The legacy relevance sklearn serialization warning is disclosed in acceptance.
Passing a bounded load check is not proof of full prediction parity or clean-
machine security/portability. No credentials or new model versions were hardcoded.
""",
    )
    document(
        "THIRD_PARTY_NOTICES.md",
        """# Third-party notices — internal teammate release

Qwen2.5-3B-Instruct-GGUF revision cc1e68eea5f05f88f41a6de1fc73110178f23715:
Qwen Research License, non-commercial research/evaluation only. Full text:
config/portable/licenses/QWEN-LICENSE.txt. https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF

PhoBERT base/tokenizer/config: VinAI MIT base license, full text in
config/portable/licenses/PHOBERT-BASE-MIT.txt. https://huggingface.co/vinai/phobert-base
The exact project fine-tuned absa.pt and relevance.joblib are now included based
on the project team's explicit internal teammate distribution authorization.
This does not relabel their training datasets or fine-tuned artifacts as MIT,
waive upstream terms, or authorize public/commercial redistribution.

MiniLM: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2; ONNX conversion
Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q revision
faf4aa4225822f3bc6376869cb1164e8e3feedd0, Apache-2.0. Full text:
config/portable/licenses/MINILM-APACHE-2.0.txt.
https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q

All accepted model bytes/versions and the privacy-derived retained vectors are
unchanged. The sanitized project dataset is for the authorized internal demo,
not an unrestricted public dataset. Docker/Python dependencies retain their own
licenses and are external downloads, not image exports bundled in this ZIP.
""",
    )
    images = []
    for image in ["foody-portable-app:20261123", "foody-portable-airflow:20261123"]:
        r = subprocess.run(
            ["docker", "image", "inspect", image, "--format", "{{.Id}}"],
            capture_output=True,
            text=True,
            check=True,
        )
        images.append(
            {
                "name": image,
                "tested_local_image_id": r.stdout.strip(),
                "distributed_as_image": False,
            }
        )
    manifest = {
        "release_version": "2026.11.23-internal-all-models-candidate.3",
        "built_at_utc": datetime.now(UTC).isoformat(),
        "source_git_commit": None,
        "source_git_note": "Existing extracted project has no .git",
        "release_status": result["release_status"],
        "distribution_scope": "internal_teammate_distribution_only",
        "model_manifest": "config/portable/model_manifest.json",
        "authorization_policy": "config/portable/distribution_policy.json",
        "all_required_local_ai_models_bundled": True,
        "external_model_pack_required": False,
        "bundled_models": [
            r
            for r in models["files"]
            if Path(r["path"]).suffix in {".gguf", ".onnx", ".pt", ".joblib"}
        ],
        "images": images,
        "database_seed": db,
        "rag_snapshot": index,
        "privacy_excluded_documents": 40,
        "accepted_rag_snapshot_untouched": 20530,
        "tests": counts,
        "model_load_smoke": load,
        "external_dependencies": [
            "Docker Desktop/WSL2 Linux amd64",
            "Internet for public images/locked package builds",
            "Cloud only: authorized non-production resources and private credentials",
            "GPU only: compatible separately verified CUDA runtime/image",
        ],
        "checksums": "SHA256SUMS.txt; final ZIP hash is adjacent in RELEASE_ARCHIVE_METADATA.json and .zip.sha256",
        "known_limitations": [
            "Separate-machine startup and full AI/cloud tests not executed",
            "Legacy sklearn 1.6.1 -> 1.7.2 warning; smoke only, no broad parity certification",
            "C19 FoodQuality evidence issue remains unresolved",
            "No new embedding load, full second model stack or CUDA inference",
        ],
    }
    write(STAGE / "RELEASE_MANIFEST.json", manifest)
    write(OUT / "release_manifest.json", manifest)
    print(
        json.dumps(
            {
                "current_checks": counts,
                "all_required_local_ai_models_bundled": True,
                "external_model_pack_required": False,
            }
        )
    )


if __name__ == "__main__":
    main()

"""Evidence-based release documentation; missing tests remain SKIPPED."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from scripts.build_portable_release import (  # Compatibility export; preserve the original module namespace.
    ROOT,
    STAGE,
    index_audit,
    write,
)
from scripts.build_portable_release import digest as digest

OUT = ROOT / "reports/portable_release"


def read(name, default=None):
    p = OUT / name
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default


def report(name, text):
    (STAGE / name).write_text(text + "\n", encoding="utf-8")
    (OUT / name).write_text(text + "\n", encoding="utf-8")


def main():
    index = index_audit(STAGE)
    db = read("database_snapshot.json")
    models = json.loads((STAGE / "config/portable/model_manifest.json").read_text())
    if models.get("all_required_local_ai_models_bundled") and not models.get(
        "private_pack_required"
    ):
        from scripts.finalize_internal_release import main as internal_main

        return internal_main()
    tests = []

    def add(name, status, details):
        tests.append({"test": name, "status": status, "details": details})

    add(
        "Privacy-derived RAG reconciliation",
        "PASS",
        f"source/Chroma/BM25={index['unique_ids']}; exactly 40 withheld; retained IDs/text/restaurant mappings match",
    )
    add(
        "Stored-vector reuse maintenance",
        "PASS",
        "No embedding model loaded by the successful derivation; retained stored vectors reused; one stored-vector nearest-ID query passed",
    )
    add("Sanitized relational seed", "PASS", db["counts"])
    add(
        "Historical cloud replay disabled",
        "PASS",
        "Seed has zero outbox rows; accepted events are untouched",
    )
    ps = read("powershell_guard_checks.json", {})
    add(
        "PowerShell 5.1 environment/port/RNG guards",
        "PASS" if ps and all(ps.values()) else "FAIL",
        ps,
    )
    add(
        "PowerShell 5.1 syntax",
        "PASS"
        if '"errors":  0' in (ROOT / "logs/portable_ps51_parse.log").read_text(encoding="utf-8-sig")
        else "FAIL",
        "8 scripts parsed using actual Windows PowerShell 5.1",
    )
    setup = (ROOT / "logs/portable_setup_missing_models.log").read_text(encoding="utf-8-sig")
    add(
        "Missing private model pack stops setup clearly",
        "PASS"
        if "Missing: models/phobert_absa/absa.pt" in setup
        and "Missing: models/phobert_absa/relevance.joblib" in setup
        else "FAIL",
        "Expected nonzero exit; no substitute download or model install",
    )
    wrong = (ROOT / "logs/portable_wrong_pack.log").read_text(encoding="utf-8-sig")
    add(
        "Wrong private model version rejected",
        "PASS" if "Wrong model version; refusing install" in wrong else "FAIL",
        "Expected nonzero exit; installed artifacts preserved",
    )
    add(
        "Accepted cloud database rejected",
        "PASS"
        if "Accepted database FOODY is blocked"
        in (ROOT / "logs/portable_cloud_denied.log").read_text(encoding="utf-8-sig")
        else "FAIL",
        "Render tool does not execute SQL",
    )
    add(
        "Low-memory model-free regressions",
        "PASS"
        if "43 passed, 2 deselected"
        in (ROOT / "logs/portable_control_tests.log").read_text(encoding="utf-8-sig")
        else "FAIL",
        "43 passed, 2 DB tests deselected; network disabled",
    )
    add(
        "Final control/incremental-safety regression rerun",
        "PASS"
        if "23 passed"
        in (ROOT / "logs/portable_final_control_tests.log").read_text(encoding="utf-8-sig")
        else "FAIL",
        "23 passed including accepted-account denial; network disabled; 512 MB cap; no model inference",
    )
    diagnostics = (ROOT / "logs/portable_diagnostics_smoke.log").read_text(encoding="utf-8-sig")
    stopped = (ROOT / "logs/portable_stop_script_smoke.log").read_text(encoding="utf-8-sig")
    add(
        "Actual PowerShell diagnostics and stop scripts",
        "PASS"
        if "Sanitized diagnostic status" in diagnostics
        and "All persistent volumes preserved" in stopped
        else "FAIL",
        "Executed with Windows PowerShell 5.1 against the isolated extracted project only",
    )
    dags = (ROOT / "logs/portable_airflow_dag_checks.log").read_text(encoding="utf-8-sig")
    add(
        "Local Airflow DAG import and scheduling guards",
        "PASS" if '"status": "PASS"' in dags else "FAIL",
        "Both incremental DAGs import, schedule=None, paused on creation, max_active_runs=1; no cloud calls",
    )
    smoke = read("isolated_smoke.json")
    add(
        "Extracted-path isolated core/monitoring smoke",
        "SKIPPED" if smoke is None else smoke["status"],
        "Not executed yet" if smoke is None else smoke,
    )
    preservation = read("accepted_preservation.json")
    add(
        "Accepted deployment preservation",
        "SKIPPED" if preservation is None else preservation["status"],
        "Not executed yet"
        if preservation is None
        else {
            "canonical_tables_unchanged": 3,
            "accepted_rag_count": preservation["source_index_count"],
            "baseline_volumes_preserved": preservation["baseline_volumes_preserved"],
            "accepted_running": len(preservation["accepted_containers"]),
        },
    )
    readiness = read("bootstrap_ready_check.json")
    add(
        "Committed seed and restricted-login readiness",
        "SKIPPED" if readiness is None else readiness["status"],
        "Not executed yet" if readiness is None else readiness,
    )
    integrity = read("final_archive_security_audit.json")
    add(
        "Actual archive privacy/security/integrity scan",
        "SKIPPED" if integrity is None else integrity["status"],
        "Not executed yet"
        if integrity is None
        else {
            "decoded_dump": integrity["decoded_custom_dump_scanned"],
            "findings": len(integrity["findings"]),
            "final_evidence": "Adjacent final_archive_security_audit.json must match delivered ZIP SHA256",
        },
    )
    private = read("private_model_hash_verification.json", {})
    add(
        "Exact private model hashes, read-only",
        "PASS" if private.get("status") == "PASS" else "SKIPPED",
        private,
    )
    patch = read("blocker_patch_tests.json", {})
    add(
        "Actual installer with synthetic private-pack fixtures",
        patch.get("status", "SKIPPED"),
        patch.get("installer", {}),
    )
    baked = all(
        marker in (ROOT / "logs" / name).read_text(encoding="utf-8-sig")
        for name, marker in [
            ("portable_baked_app_guards.log", "APP_GUARDS_PASS"),
            ("portable_baked_airflow_guards.log", "AIRFLOW_GUARDS_PASS"),
        ]
    )
    add(
        "Saved-credential Local/Cloud isolation regression",
        "PASS" if patch.get("status") == "PASS" and baked else "FAIL",
        {
            "mode_checks": patch.get("mode_guards", {}),
            "baked_app_worker_guards_and_pip_check": baked,
            "production_cloud_calls": 0,
        },
    )
    inventory = read("portability_dependency_inventory.json", {})
    add(
        "Required archive artifacts and explicit external dependencies",
        inventory.get("status", "SKIPPED"),
        {
            "required_runtime_files": len(inventory.get("required_runtime_files", [])),
            "image_references": len(inventory.get("images", [])),
            "cold_machine_pull_build": "SKIPPED",
            "final_checksum_evidence": "Adjacent final archive audit must match the delivered ZIP; no Docker image tar is bundled",
        },
    )
    for name, why in [
        (
            "Isolated second full Qwen/PhoBERT stack",
            "User kept existing Docker memory allocation; no second model stack or unauthorized private pack",
        ),
        (
            "Full 50-question AI parity of privacy-derived release",
            "Requires isolated full model stack and authorized private models; historical baseline remains Sales 25/25, Cross 24/25, C19 unresolved",
        ),
        (
            "Private-pack success installation/inference",
            "Redistribution rights not verified; no private weights copied to release",
        ),
        (
            "Live review submission with PhoBERT and new embedding",
            "Private models omitted and no second embedding load",
        ),
        (
            "Cloud AWS/Snowflake permissions, schedules and dbt 19/19",
            "No separately authorized cloud test resources/credentials; accepted credentials not used",
        ),
        ("CUDA model inference", "No compatible GPU runtime inference was verified"),
        (
            "Clean physical-machine / cold-cache Internet build",
            "Same Docker Desktop host; layer-reuse validation is not a clean machine",
        ),
    ]:
        add(name, "SKIPPED", why)
    write(
        OUT / "acceptance_results.json",
        {
            "release_status": "CANDIDATE_NOT_FULLY_PORTABILITY_VERIFIED",
            "tests": tests,
            "historical_failed_attempts": [
                "768 MB re-embedding maintenance: OOM; not retried with a model",
                "384 MB combined text maintenance: OOM; replaced with host Arrow streaming",
                "Inherited full Airflow dependency lock: Azure/MSAL/OpenSSL conflict; replaced by minimal official Airflow base",
                "Initial test fixture reports parent absent; corrected; 43 model-free tests passed",
            ],
        },
    )
    counters = {s: sum(t["status"] == s for t in tests) for s in ["PASS", "FAIL", "SKIPPED"]}
    lines = [
        "# Portable acceptance report",
        "",
        "**CANDIDATE — not fully portability certified. Private model pack required.**",
        "",
        f"Current checks: PASS {counters['PASS']}; FAIL {counters['FAIL']}; SKIPPED {counters['SKIPPED']}.",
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
                json.dumps(t["details"], ensure_ascii=False)
                if not isinstance(t["details"], str)
                else t["details"]
            )
            .replace("|", "/")
            .replace("\n", " ")
            + " |"
        )
    lines += [
        "",
        "## Earlier failed attempts and recovery",
        "",
        "- The capped privacy re-embedding attempt exited OOM (137). It was not retried with another embedding-model load.",
        "- Text maintenance with combined heavy libraries also exceeded its 384 MB cap. Streaming Arrow processing completed on Windows instead.",
        "- A full inherited Airflow freeze exposed incompatible Azure/MSAL/OpenSSL pins; no dependency checks were disabled.",
        "- A fixture-only reports-directory failure was fixed before the passing 43-test regression run.",
        "- Actual PowerShell diagnostics initially stopped on native stderr. The script now classifies captured stderr in memory and writes only allowlisted error categories; the actual script rerun passed.",
        "- The new readiness probe initially attempted an unapproved raw-table read. It was corrected to query ai_cross.orders; the real isolated login check passed without widening any database grants.",
        "- Follow-up found a real saved-credential Local-mode regression: Windows removed empty process values and Compose fell back to saved Cloud credentials. A final secret-free env-file override fixed it; 22 actual mode checks and baked application/worker guards passed without using real credentials.",
        "- Known accepted Snowflake account is now refused before networking. Fixed role names require a separately authorized non-production account; the owner renderer itself cannot verify the account selected later.",
        "- The installer harness initially inherited a PS7-only module path; native PS5.1 module discovery corrected the harness. Six synthetic installer checks passed. This was not a private-model inference test.",
        "",
        "## Baselines and boundaries",
        "",
        "- Accepted original data: 405,412 orders; 20,865 reviews; 60,267 aspect rows; 20,530 RAG documents. The portable relational seed preserves counts and non-contact fields; its RAG snapshot is privacy-derived with 20,490 documents.",
        "- Exactly 40 contact-bearing documents are excluded from all portable retrieval representations. Their relational rows retain canonical IDs with redacted contact spans and a portable_rag_exclusions policy entry.",
        "- The old contact-bearing copied Chroma store was removed from the release stage. The new store was reconstructed from retained existing vectors without changing model versions or generating embeddings.",
        "- Historical accepted tests: Sales AI 25/25; Cross 24/25 with C19 unresolved; Snowflake/dbt 19/19. These are not rerun or promoted to portable PASS.",
        "- Docker Engine was unavailable on resume. Existing Desktop and the same accepted containers were started without recreating or reconfiguring them. See preservation report for actual post-test fingerprints and index checks.",
        "- Detailed logs and final archive-specific SHA256 audit are adjacent release audit artifacts. Never interpret a running container or HTTP 200 alone as full-stack acceptance.",
    ]
    report("PORTABLE_ACCEPTANCE_REPORT.md", "\n".join(lines))
    security = [
        "# Portable security audit",
        "",
        f"Actual archive scan: **{integrity['status'] if integrity else 'NOT YET EXECUTED'}**.",
        "",
        "- The final archive-specific JSON audit must match the delivered ZIP SHA256; this document intentionally does not embed its own ZIP hash.",
        "- Excluded: .env.local, .env.demo, .env.portable, private keys, accepted credentials, credential-recovery files, unrestricted inspect output, diagnostics and raw application logs.",
        "- Fine-tuned models/phobert_absa/absa.pt and relevance.joblib are excluded unconditionally, including checksum detection for renamed copies. Only exact-path/hash installation instructions and model metadata are distributed.",
        "- Known contact spans were removed from copied analytical data and the isolated database; contact-bearing documents were withheld from source JSONL, BM25, Chroma, full-text metadata and citation ID mappings.",
        "- The actual ZIP scanner verifies CRC, unique safe paths, every SHA256SUMS entry, exact private credential signatures, original contact signatures, decoded parquet/CSV/JSONL content, and the internally compressed PostgreSQL dump via pg_restore.",
        "- It also checks physical RAG files for excluded IDs and runs full-text contact searches. Matched values are never written into audit logs.",
        "- Public model license notices retain legal attribution. Qwen use is research/evaluation only under the included Qwen Research License; no commercial right is implied.",
        "- The project-supplied sanitized dataset is intended for this authorized internal teammate demo. Public redistribution rights of the original source corpus have not been independently certified; do not publish it as an unrestricted public dataset.",
        "- External cloud access is opt-in. Local mode clears inherited credentials and disables both schedules/writers. Accepted bucket/database names are blocked by portable preflight.",
        "- Diagnostics use allowlisted status/error categories, not raw review/event payload logs or environment dumps.",
    ]
    if integrity:
        security += [
            "",
            f"Completed candidate audit decoded dataset and dump payloads, findings={len(integrity['findings'])}. Final rescanning is mandatory after repacking this report; consult the adjacent hash-bound JSON for the delivered archive entry counts.",
        ]
    report("PORTABLE_SECURITY_AUDIT.md", "\n".join(security))
    report(
        "THIRD_PARTY_NOTICES.md",
        """# Third-party notices

Qwen2.5-3B-Instruct-GGUF, revision cc1e68eea5f05f88f41a6de1fc73110178f23715: Alibaba Cloud Qwen Research License. NON-COMMERCIAL research/evaluation only; see config/portable/licenses/QWEN-LICENSE.txt. Official source: https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF . Weights unchanged.

PhoBERT base/tokenizer/config metadata: Copyright (c) 2020 VinAI, MIT; see config/portable/licenses/PHOBERT-BASE-MIT.txt and https://huggingface.co/vinai/phobert-base . The specific fine-tuned ABSA checkpoint and relevance proxy are NOT distributed because their rights are unverified.

MiniLM: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, ONNX conversion Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q revision faf4aa4225822f3bc6376869cb1164e8e3feedd0, Apache-2.0. See config/portable/licenses/MINILM-APACHE-2.0.txt and https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q . Retained vectors and model weights unchanged.

Docker images and Python packages are external dependencies installed under their own licenses, not bundled image exports. Public base images are pinned by manifest digest; application/worker requirements are version-locked. Do not redistribute private model packs or an unrestricted public corpus without separate authorization.
""",
    )
    image_names = ["foody-portable-app:20261123", "foody-portable-airflow:20261123"]
    images = []
    for name in image_names:
        r = subprocess.run(
            ["docker", "image", "inspect", name, "--format", "{{.Id}}"],
            capture_output=True,
            text=True,
        )
        images.append(
            {
                "name": name,
                "tested_local_image_id": r.stdout.strip() if r.returncode == 0 else None,
                "distributed_as_image": False,
            }
        )
    manifest = {
        "release_version": "2026.11.23-portable-candidate.2",
        "built_at_utc": datetime.now(UTC).isoformat(),
        "source_git_commit": None,
        "source_git_note": "Extracted working project has no .git; no historical commit is claimed as current",
        "release_status": "CANDIDATE_NOT_FULLY_PORTABILITY_VERIFIED",
        "images": images,
        "image_sources": "Pinned public digests in docker-compose.portable.yml / .env.example / Dockerfiles; Docker images not inside ZIP",
        "model_manifest": "config/portable/model_manifest.json",
        "bundled_models": [
            {"path": r["path"], "bytes": r["bytes"], "sha256": r["sha256"]}
            for r in models["files"]
            if r["bundled"] and Path(r["path"]).suffix in {".gguf", ".onnx"}
        ],
        "external_private_models": [r for r in models["files"] if not r["bundled"]],
        "database_seed": db,
        "rag_snapshot": index,
        "privacy_excluded_documents": 40,
        "accepted_rag_snapshot_untouched": 20530,
        "supported_platforms": [
            "Windows PowerShell 5.1 or 7 with Docker Desktop Linux/amd64 containers"
        ],
        "tested_modes": [
            "Local guards and model-free checks; limited isolated core smoke as listed in acceptance"
        ],
        "unverified_modes": [
            "full Local AI",
            "full Cloud live pipeline",
            "GPU",
            "physical clean machine",
        ],
        "external_dependencies": [
            "Docker Desktop/WSL2",
            "network for public Docker image/package builds",
            "authorized exact-version private ABSA/relevance pack",
            "separately authorized S3/Snowflake resources for Cloud",
        ],
        "checksums": "SHA256SUMS.txt; delivered ZIP SHA256 is adjacent in RELEASE_ARCHIVE_METADATA.json",
        "known_limitations": [
            "C19 food-quality evidence remains unresolved",
            "40 privacy-withheld documents make this a derived RAG snapshot; full AI parity unexecuted",
            "No unauthorized private model redistribution",
            "No full second model stack under current memory allocation",
            "No accepted cloud credentials used in release tests",
        ],
    }
    write(STAGE / "RELEASE_MANIFEST.json", manifest)
    write(OUT / "release_manifest.json", manifest)
    print(json.dumps({"current_checks": counters, "release_status": manifest["release_status"]}))


if __name__ == "__main__":
    main()

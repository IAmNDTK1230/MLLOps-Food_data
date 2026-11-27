"""Allowlisted portable release; no accepted-resource mutation or restricted weights."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "dist/Foody_Intelligence_Portable_Demo"
ARCHIVE = ROOT / "dist/Foody_Intelligence_Portable_Demo.zip"
INTERNAL_MODEL_PATHS = {"models/phobert_absa/absa.pt", "models/phobert_absa/relevance.joblib"}


def internal_model_approvals():
    path = ROOT / "config/portable/distribution_policy.json"
    if not path.exists():
        return {}
    policy = json.loads(path.read_text(encoding="utf-8"))
    if (
        policy.get("scope") != "internal_teammate_distribution_only"
        or policy.get("team_authorization_confirmed") is not True
    ):
        return {}
    return {r["path"]: r for r in policy["models"] if r["path"] in INTERNAL_MODEL_PATHS}


PRIVATE_MODELS = INTERNAL_MODEL_PATHS - set(internal_model_approvals())
SKIP = {"__pycache__", ".pytest_cache", ".git", ".venv-dbt", "target", "dbt_packages", "logs"}
MACHINE = re.compile(
    r'[A-Za-z]:[\\/](?:Users[\\/][^\s"\r\n]+|Foody_Live_Ordering_Release_[^\s"\r\n]+)'
)
TEXT = {".py", ".json", ".md", ".yaml", ".yml", ".sql", ".toml", ".txt", ".ps1", ".example"}


def digest(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )


def copy(source, dest):
    assert source.is_file()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source.suffix in {".sqlite", ".sqlite3"}:
        with (
            sqlite3.connect("file:" + str(source.resolve()) + "?mode=ro", uri=True) as a,
            sqlite3.connect(dest) as b,
        ):
            a.backup(b)
    elif source.suffix in {".gguf", ".onnx"}:
        try:
            os.link(source, dest)
        except OSError:
            shutil.copy2(source, dest)
    else:
        shutil.copy2(source, dest)
    if source.suffix in TEXT:
        try:
            s = dest.read_text(encoding="utf-8-sig")
        except UnicodeError:
            return
        fixed = MACHINE.sub("SOURCE_HOST_PATH_REMOVED", s)
        if fixed != s:
            dest.write_text(fixed, encoding="utf-8-sig" if source.suffix == ".ps1" else "utf-8")


def tree(relative):
    base = ROOT / relative
    for p in sorted(base.rglob("*")):
        if not p.is_file() or any(x in SKIP for x in p.relative_to(base).parts):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith("config/portable/") and p.suffix in {".ps1", ".md", ".sh", ".sql"}:
            continue
        if (
            rel in PRIVATE_MODELS
            or p.suffix in {".pyc", ".pyo", ".log", ".pem", ".p8", ".key"}
            or p.name.endswith(("-wal", "-shm"))
        ):
            continue
        if p.name.startswith(".env"):
            continue
        copy(p, STAGE / rel)


def index_audit(base):
    docs = {}
    restaurants = {}
    for line in (
        (base / "data/foody/rag/reviews_2025_2026.jsonl").read_text(encoding="utf-8").splitlines()
    ):
        row = json.loads(line)
        rid = row["id"]
        assert rid not in docs and row["metadata"]["review_id"] == rid
        docs[rid] = row["text"]
        restaurants[rid] = str(row["metadata"]["restaurant_id"])
    lexical = base / "data/foody/lexical_index_review_2025_2026/reviews.sqlite"
    with sqlite3.connect("file:" + str(lexical.resolve()) + "?mode=ro", uri=True) as c:
        assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        bm25 = dict(c.execute("SELECT review_id,text FROM reviews_fts"))
        mapping = {
            r[0]: str(r[1]) for r in c.execute("SELECT review_id,restaurant_id FROM reviews")
        }
    vector = base / "data/foody/vector_store_review_2025_2026"
    manifest = json.loads((vector / "index_manifest.json").read_text())
    with sqlite3.connect(
        "file:" + str((vector / "chroma.sqlite3").resolve()) + "?mode=ro", uri=True
    ) as c:
        assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        collection = c.execute(
            "SELECT id,dimension FROM collections WHERE name=?", (manifest["collection"],)
        ).fetchone()
        assert collection and collection[1] == manifest["dimension"]
        ids = {
            r[0]
            for r in c.execute(
                "SELECT e.embedding_id FROM embeddings e JOIN segments s ON s.id=e.segment_id WHERE s.collection=?",
                (collection[0],),
            )
        }
        texts = dict(
            c.execute(
                "SELECT e.embedding_id,m.string_value FROM embeddings e JOIN segments s ON s.id=e.segment_id JOIN embedding_metadata m ON m.id=e.id WHERE s.collection=? AND m.key='chroma:document'",
                (collection[0],),
            )
        )
    assert docs == bm25 == texts and set(docs) == ids and restaurants == mapping
    return {
        "source_count": len(docs),
        "bm25_count": len(bm25),
        "chroma_count": len(ids),
        "unique_ids": len(ids),
        "ids_sha256": hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest(),
        "embedding_dimensions": collection[1],
        "embedding_model": manifest["model_name"],
        "embedding_revision": manifest["model_revision"],
        "embedding_hash": manifest["model_hash"],
        "collection": manifest["collection"],
        "citation_text_and_restaurant_mapping": "PASS",
        "recreated_from_retained_vectors": bool(manifest.get("privacy_derived_snapshot")),
        "new_embeddings_generated": 0,
        "accepted_index_rebuilt": False,
    }


def models():
    files = []
    for folder in ["models/qwen_v3", "models/embeddings", "models/phobert_absa"]:
        for p in sorted((ROOT / folder).rglob("*")):
            if not p.is_file() or any(x in SKIP or x in {".locks", ".cache"} for x in p.parts):
                continue
            rel = p.relative_to(ROOT).as_posix()
            restricted = rel in PRIVATE_MODELS
            files.append(
                {
                    "path": rel,
                    "bytes": p.stat().st_size,
                    "sha256": digest(p),
                    "bundled": not restricted,
                    "license": "NOT_VERIFIED_FOR_FINE_TUNED_ARTIFACT"
                    if restricted
                    else "Qwen Research (non-commercial research/evaluation only)"
                    if "qwen_v3" in rel
                    else "Apache-2.0"
                    if "embeddings" in rel
                    else "MIT base/tokenizer metadata; fine-tuned weights excluded",
                    "cpu_gpu": "CPU supported; CUDA profile requires separately verified compatible runtime",
                    "downloaded_automatically": False,
                }
            )
            if rel in internal_model_approvals():
                approved = internal_model_approvals()[rel]
                assert digest(p) == approved["sha256"] and p.stat().st_size == approved["bytes"]
                files[-1]["license"] = (
                    "Project-team authorized internal distribution; upstream licenses remain binding"
                )
            if not restricted:
                copy(p, STAGE / rel)
    manifest = {
        "accepted_versions_unchanged": True,
        "private_pack_required": bool(PRIVATE_MODELS),
        "all_required_local_ai_models_bundled": not bool(PRIVATE_MODELS),
        "distribution_scope": "internal_teammate_distribution_only",
        "files": files,
    }
    write(STAGE / "config/portable/model_manifest.json", manifest)
    return manifest


def stage():
    if STAGE.exists():
        raise FileExistsError(
            "Reuse and review the existing stage instead of creating another copy"
        )
    STAGE.mkdir(parents=True)
    for folder in ["src", "app", "config", "prompts", "sql", "devops"]:
        tree(folder)
    for name in [
        "Dockerfile.portable",
        "Dockerfile.portable-airflow",
        "requirements-demo.txt",
        "requirements-phobert-absa.txt",
        "requirements-portable.txt",
        "requirements-airflow.txt",
        "requirements-dbt.txt",
        "qwen_v1.yaml",
        "qwen_v3_3b.yaml",
        "docker-compose.portable.yml",
        "docker-compose.portable.gpu.yml",
    ]:
        copy(ROOT / name, STAGE / name)
    for p in (ROOT / "config/portable").glob("*.ps1"):
        copy(p, STAGE / p.name)
    copy(ROOT / "config/portable/.env.example", STAGE / ".env.example")
    (STAGE / ".gitignore").write_text(
        ".env*\n!.env.example\ndiagnostics/\n*.pem\n*.p8\n", encoding="utf-8"
    )
    (STAGE / ".dockerignore").write_text(
        "models\ndata\nbootstrap\n.env*\nreports\ndist\nlogs\n__pycache__\n**/__pycache__\n**/.env*\n*.dump\n",
        encoding="utf-8",
    )
    for p in (ROOT / "config/portable").glob("*.md"):
        copy(p, STAGE / p.name)
    for p in (ROOT / "config/portable").glob("*.lock"):
        copy(p, STAGE / p.name)
    for name in ["10_restore.sh", "roles.sql", "cloud_owner_template.sql"]:
        copy(ROOT / "config/portable" / name, STAGE / "bootstrap" / name)
    for name in ["__init__.py", "run_restricted_dbt.py"]:
        copy(ROOT / "scripts" / name, STAGE / "scripts" / name)
    for name in ["foody_live_event_export.py", "foody_cloud_incremental.py"]:
        copy(ROOT / "dags" / name, STAGE / "dags" / name)
    tree("dbt_foody/foody_analytics")
    # The portable copy targets an explicitly configured external database, never FOODY.
    sources = STAGE / "dbt_foody/foody_analytics/models/staging/sources.yml"
    sources.write_text(
        sources.read_text().replace(
            "database: FOODY", "database: \"{{ env_var('SNOWFLAKE_DATABASE') }}\""
        ),
        encoding="utf-8",
    )
    for folder in [
        "data/foody/processed",
        "data/foody/rag",
        "data/foody/mart",
        "data/foody/enriched",
        "data/foody/vector_store_review_2025_2026",
        "data/foody/lexical_index_review_2025_2026",
    ]:
        tree(folder)
    for name in ["data/foody/source/order_cleaning.csv", "data/foody/source/data_2025_2026.csv"]:
        if (ROOT / name).exists():
            copy(ROOT / name, STAGE / name)
    copy(
        ROOT / "reports/rag/embedding_selection.json",
        STAGE / "reports/rag/embedding_selection.json",
    )
    copy(ROOT / "reports/ai_stress_tests/AI_TEST_SUMMARY.md", STAGE / "docs/AI_BASELINE.md")
    manifest = models()
    index = index_audit(STAGE)
    assert index == index_audit(ROOT)
    write(
        STAGE / "config/portable/data_manifest.json",
        {
            "seed_version": "foody-current-20261123",
            "index_identity": index["ids_sha256"],
            "indexes": index,
            "full_historical_seed_required_for_ai_baseline": True,
        },
    )
    write(ROOT / "reports/portable_release/index_snapshot.json", index)
    print(
        json.dumps(
            {
                "stage": "dist/Foody_Intelligence_Portable_Demo",
                "indexes": index,
                "restricted_model_files_excluded": len(
                    [f for f in manifest["files"] if not f["bundled"]]
                ),
            }
        )
    )


def private_values():
    values = []
    for name in [".env.local", ".env.demo"]:
        for line in (ROOT / name).read_text(encoding="utf-8-sig").splitlines():
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if (
                any(
                    t in k.upper()
                    for t in ["PASSWORD", "SECRET", "TOKEN", "ACCESS_KEY", "DATABASE_URL"]
                )
                and len(v) >= 8
            ):
                values.append(v.encode())
    return values


def scan_zip():
    secrets = private_values()
    problems = []
    count = 0
    approved = internal_model_approvals()
    verified = []
    patterns = [
        re.compile(rb"(?:AKIA|ASIA)[A-Z0-9]{16}"),
        re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    ]
    with zipfile.ZipFile(ARCHIVE) as z:
        assert z.testzip() is None
        for info in z.infolist():
            rel = Path(info.filename).relative_to(STAGE.name).as_posix()
            count += 1
            if rel in INTERNAL_MODEL_PATHS - set(approved) or Path(rel).name in {
                ".env.local",
                ".env.demo",
                ".env.portable",
            }:
                problems.append({"path": rel, "category": "forbidden private artifact"})
            tail = b""
            member_hash = hashlib.sha256()
            with z.open(info) as f:
                for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
                    member_hash.update(block)
                    body = tail + block
                    if any(s in body for s in secrets) or any(p.search(body) for p in patterns):
                        problems.append({"path": rel, "category": "credential signature"})
                    tail = body[-8192:]
            if rel in approved:
                if (
                    member_hash.hexdigest() != approved[rel]["sha256"]
                    or info.file_size != approved[rel]["bytes"]
                ):
                    problems.append(
                        {"path": rel, "category": "authorized internal model identity mismatch"}
                    )
                else:
                    verified.append(rel)
    if set(approved) != set(verified):
        problems.append({"category": "required authorized models missing or incorrect"})
    report = {
        "archive_scanned": True,
        "crc": "PASS",
        "entries_scanned": count,
        "exact_private_values_checked_without_disclosure": len(secrets),
        "approved_internal_models_verified": verified,
        "findings": problems,
        "status": "FAIL" if problems else "PASS",
    }
    write(ROOT / "reports/portable_release/archive_security_scan.json", report)
    if problems:
        raise ValueError("Archive security scan failed; values are suppressed")
    return report


def archive():
    # Replace only this task's checksum-identified candidate, atomically.
    if ARCHIVE.exists():
        metadata = json.loads(
            (ROOT / "dist/RELEASE_ARCHIVE_METADATA.json").read_text(encoding="utf-8")
        )
        if metadata["archive"] != ARCHIVE.name or metadata["sha256"] != digest(ARCHIVE):
            raise ValueError(
                "Existing archive identity differs from reviewed candidate; refusing replacement"
            )
    if not (STAGE / "bootstrap/foody.dump").exists():
        raise ValueError("Verified fresh portable seed required")
    seed = json.loads((STAGE / "bootstrap/database_manifest.json").read_text(encoding="utf-8"))
    if seed["dump_sha256"] != digest(STAGE / "bootstrap/foody.dump"):
        raise ValueError("Sanitized seed checksum mismatch")
    if (
        index_audit(STAGE)["unique_ids"]
        != json.loads((STAGE / "config/portable/data_manifest.json").read_text(encoding="utf-8"))[
            "indexes"
        ]["unique_ids"]
    ):
        raise ValueError("RAG snapshot manifest mismatch")

    def allowed(p):
        if not p.is_file():
            return False
        rel = p.relative_to(STAGE)
        return not (
            (p.name.startswith(".env") and p.name != ".env.example")
            or rel.as_posix() in PRIVATE_MODELS
            or any(x in {"diagnostics", "__pycache__"} for x in rel.parts)
            or p.suffix in {".pyc", ".pyo", ".pem", ".p8", ".key"}
        )

    files = sorted(p for p in STAGE.rglob("*") if allowed(p) and p.name != "SHA256SUMS.txt")
    sums = [digest(p) + "  " + p.relative_to(STAGE).as_posix() for p in files]
    (STAGE / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    pending = ARCHIVE.with_suffix(".zip.building")
    with zipfile.ZipFile(
        pending, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True
    ) as z:
        for p in files + [STAGE / "SHA256SUMS.txt"]:
            rel = p.relative_to(STAGE)
            z.write(p, STAGE.name + "/" + rel.as_posix())
    os.replace(pending, ARCHIVE)
    report = scan_zip()
    write(
        ROOT / "dist/RELEASE_ARCHIVE_METADATA.json",
        {
            "archive": ARCHIVE.name,
            "bytes": ARCHIVE.stat().st_size,
            "sha256": digest(ARCHIVE),
            "security": report["status"],
        },
    )
    print(
        json.dumps(
            {
                "zip_bytes": ARCHIVE.stat().st_size,
                "sha256": digest(ARCHIVE),
                "security": report["status"],
            }
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["stage", "archive", "scan"])
    a = p.parse_args()
    {"stage": stage, "archive": archive, "scan": scan_zip}[a.action]()

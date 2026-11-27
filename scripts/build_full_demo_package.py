"""Build one reviewed portable stage and one ZIP; never train or rebuild indexes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "Foody_Intelligence_Final_Portable"
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    ".ftenv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".cache",
    ".locks",
    "node_modules",
    "tmp",
    "temp",
    "recovery_originals",
    ".idea",
    ".vscode",
    "logs",
    "state",
    "coverage",
    "release",
    "target",
    "dbt_packages",
}
TEXT_SUFFIXES = {
    ".py",
    ".ps1",
    ".txt",
    ".md",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".toml",
    ".sql",
    ".csv",
    ".ini",
    ".cfg",
    ".example",
}
SOURCE_DIRS = (
    "src",
    "app",
    "scripts",
    "tests",
    "dags",
    "dbt",
    "sql",
    "prompts",
    "config",
    "docs",
    "devops",
    "reports",
)
DATA_FILES = (
    "data/foody/source/order_cleaning.csv",
    "data/foody/source/data_2025_2026.csv",
    "data/foody/processed/reviews_2025_2026_enriched.parquet",
    "data/foody/processed/reviews_2025_2026.parquet",
    "data/foody/processed/reviews_2025_2026_manifest.json",
    "data/foody/rag/reviews_2025_2026.jsonl",
    "data/foody/enriched/reviews.parquet",
)
DATA_DIRS = (
    "data/foody/vector_store_review_2025_2026",
    "data/foody/lexical_index_review_2025_2026",
    "data/foody/mart",
    "data/experiments/vlsp2018_restaurant/raw",
)
MODEL_FILES = (
    "models/tfidf_logreg.joblib",
    "models/aspect_tfidf.joblib",
    "models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf",
    "models/qwen_v3/provenance.json",
)
MODEL_DIRS = ("models/phobert_absa", "models/embeddings")
MACHINE = re.compile(
    r'[A-Za-z]:[\\/]+(?:Users[\\/]+[^\\/\s"<>]+|Foody_Live_Ordering_Release_\d+)[^\r\n"<>|]*'
)
SECRET_PATTERNS = [
    re.compile(rb"(?:AKIA|ASIA)[A-Z0-9]{16}"),
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{40,}"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
]


def digest(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def include(p, base):
    rel = p.relative_to(base)
    if any(x in EXCLUDE_DIRS for x in rel.parts):
        return False
    if p.name.startswith(".env") and p.name not in {".env.example", ".env.demo.example"}:
        return False
    if p.name.endswith(("-wal", "-shm")):
        return False
    if p.suffix in {".pyc", ".pyo", ".zip", ".pem", ".p8", ".key", ".sqlite-wal", ".sqlite-shm"}:
        return False
    if p.suffix == ".log" and "phobert" not in rel.parts:
        return False
    if "vlsp2018_absa" in rel.parts and p.suffix == ".pt":
        return False
    if "vlsp2018_absa" in rel.parts and any(x in rel.parts for x in ["preprocessed", "cache"]):
        return False
    if len(rel.parts) > 1 and rel.parts[:2] == ("reports", "portable"):
        return False
    if any(x in p.name for x in ["diagnostics", "focus_probe", "guard_probe"]):
        return False
    return True


def files_under(base):
    for here, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for name in names:
            p = Path(here) / name
            if p.is_file() and include(p, base):
                yield p


def copy_file(p, stage):
    rel = p.relative_to(ROOT)
    dst = stage / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Only immutable runtime model binaries use hardlinks. Databases/indexes/text
    # are independent copies so validation can never mutate working-source data.
    if rel.parts[0] == "models" and p.suffix in {".pt", ".gguf", ".onnx", ".joblib"}:
        try:
            os.link(p, dst)
            return
        except OSError:
            pass
    shutil.copy2(p, dst)
    if p.suffix in TEXT_SUFFIXES or p.name.startswith("Dockerfile"):
        try:
            s = dst.read_text(encoding="utf-8-sig")
        except UnicodeError:
            return
        normalized = MACHINE.sub("ORIGINAL_HOST_PATH", s)
        if normalized != s:
            dst.write_bytes(normalized.encode("utf-8"))


def scan(stage):
    problems = []
    # Exact private values are compared without logging their contents.
    private = []
    for name in [".env.local", ".env.demo"]:
        p = ROOT / name
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                if "=" not in line or line.lstrip().startswith("#"):
                    continue
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if (
                    any(x in k.upper() for x in ["PASSWORD", "SECRET", "TOKEN", "ACCESS_KEY"])
                    and len(v) >= 8
                    and not v.startswith("<")
                ):
                    private.append(v.encode())
    for p in stage.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(stage)
        if p.name.startswith(".env") and p.name not in {".env.example", ".env.demo.example"}:
            problems.append(str(rel) + ": private environment file")
        if not include(p, stage) and rel.parts[:2] != ("reports", "portable"):
            problems.append(str(rel) + ": forbidden file")
        if p.suffix not in TEXT_SUFFIXES and not p.name.startswith("Dockerfile"):
            continue
        body = p.read_bytes()
        if any(rx.search(body) for rx in SECRET_PATTERNS) or any(v in body for v in private):
            problems.append(str(rel) + ": credential signature")
        if MACHINE.search(body.decode("utf-8", errors="replace")):
            problems.append(str(rel) + ": machine-specific path")
    if problems:
        raise ValueError("Portable scan failed: " + json.dumps(problems))
    return {
        "status": "PASS",
        "secret_scan": "PASS",
        "machine_path_scan": "PASS",
        "private_env_files": "EXCLUDED",
    }


def stage_files(stage):
    if stage.exists():
        raise FileExistsError("One stage already exists; inspect it rather than creating another")
    stage.mkdir(parents=True)
    for name in (
        SOURCE_DIRS
        + DATA_DIRS
        + MODEL_DIRS
        + (
            "experiments/vlsp2018_absa",
            "outputs/experiments",
        )
    ):
        for p in files_under(ROOT / name):
            if p.is_file() and include(p, ROOT):
                copy_file(p, stage)
    for pat in ["Dockerfile*", "docker-compose*.yml", "requirements*.txt", "qwen_*.yaml", "*.ps1"]:
        for p in ROOT.glob(pat):
            copy_file(p, stage)
    for name in (
        (
            "pyproject.toml",
            "README.md",
            "DEMO_README.md",
            ".dockerignore",
            ".env.example",
            ".env.demo.example",
            "database/foody.dump",
            "database/snapshot_manifest.json",
        )
        + DATA_FILES
        + MODEL_FILES
    ):
        copy_file(ROOT / name, stage)
    # Metadata only for the research checkpoint: production checkpoint stays current.
    p = ROOT / "models/phobert_absa_retrained/training_config.json"
    copy_file(p, stage)
    provenance = stage / "models/qwen_v3/provenance.json"
    obj = json.loads(provenance.read_text())
    obj["server_executable"] = "docker:qwen"
    provenance.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    meta = stage / "experiments/vlsp2018_absa/phobert/checkpoints/PACKAGED_CHECKPOINT_METADATA.json"
    meta.parent.mkdir(parents=True, exist_ok=True)
    saved = json.loads(
        (ROOT / "experiments/vlsp2018_absa/phobert/checkpoints/training_state.json").read_text()
    )
    meta.write_text(
        json.dumps(
            {
                "best_epoch": 8,
                "completed_epochs": 8,
                "research_best_sha256": digest(ROOT / "models/phobert_absa_retrained/absa.pt"),
                "production_sha256": digest(ROOT / "models/phobert_absa/absa.pt"),
                "saved_training_state": saved,
                "research_weights_and_resume_bundle_included": False,
                "reason": "Runtime requires production weights only; completed metrics and checkpoint metadata retained.",
            },
            indent=2,
        )
        + "\n"
    )
    acceptance = stage / "reports/portable"
    acceptance.mkdir(parents=True, exist_ok=True)
    (acceptance / "stage_scan.json").write_text(json.dumps(scan(stage), indent=2) + "\n")
    print(
        json.dumps(
            {
                "stage": str(stage),
                "files": sum(p.is_file() for p in stage.rglob("*")),
                "bytes": sum(p.stat().st_size for p in stage.rglob("*") if p.is_file()),
            }
        )
    )


def archive_stage(stage, archive):
    if archive.exists():
        raise FileExistsError("Final ZIP already exists; will not create or replace another")
    # The requested clean-extraction acceptance happens AFTER this single ZIP is
    # built. Gate here on the accepted source and fresh independently checked dump;
    # save fresh-extraction results beside the ZIP rather than rewriting it.
    accepted = json.loads(
        (stage / "reports/cross_chat/v4_acceptance_report.json").read_text(encoding="utf-8")
    )
    snapshot = json.loads((stage / "database/snapshot_manifest.json").read_text(encoding="utf-8"))
    if accepted["23_READY_FOR_PORTABLE_PACKAGING"] != "YES" or snapshot["status"] != "PASS":
        raise ValueError("Accepted source and fresh snapshot verification are required")
    if snapshot["dump_sha256"] != digest(stage / "database/foody.dump"):
        raise ValueError("Fresh dump checksum mismatch")
    scan(stage)
    files = sorted(
        p
        for p in stage.rglob("*")
        if p.is_file() and not any(x in EXCLUDE_DIRS for x in p.relative_to(stage).parts)
    )
    manifest = stage / "PACKAGE_MANIFEST.txt"
    manifest.write_text(
        "Package: "
        + NAME
        + "\nRuntime: production PhoBERT, Qwen2.5-3B GGUF, MiniLM ONNX, legacy TF-IDF\nResearch weights/resume/cache excluded; completed experiment results retained.\n"
        + "\n".join(f"{p.relative_to(stage).as_posix()} | {p.stat().st_size}" for p in files)
        + "\n",
        encoding="utf-8",
    )
    files = sorted(
        p
        for p in stage.rglob("*")
        if p.is_file() and not any(x in EXCLUDE_DIRS for x in p.relative_to(stage).parts)
    )
    with zipfile.ZipFile(
        archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True
    ) as z:
        for p in files:
            z.write(p, Path(NAME) / p.relative_to(stage))
    with zipfile.ZipFile(archive) as z:
        bad = z.testzip()
        if bad:
            raise ValueError("ZIP CRC failure: " + bad)
        for i in z.infolist():
            if Path(i.filename).name.startswith(".env") and Path(i.filename).name not in {
                ".env.example",
                ".env.demo.example",
            }:
                raise ValueError("Private environment file in ZIP")
            if Path(i.filename).suffix in TEXT_SUFFIXES:
                body = z.read(i)
                if any(rx.search(body) for rx in SECRET_PATTERNS) or MACHINE.search(
                    body.decode("utf-8", errors="replace")
                ):
                    raise ValueError("Final ZIP scan failed: " + i.filename)
        result = {
            "zip": str(archive),
            "zip_bytes": archive.stat().st_size,
            "sha256": digest(archive),
            "file_count": len(z.infolist()),
            "uncompressed_bytes": sum(i.file_size for i in z.infolist()),
            "crc": "PASS",
            "secret_path_scan": "PASS",
        }
    (archive.parent / "FINAL_ZIP_METADATA.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--stage-only", action="store_true")
    ap.add_argument("--archive-only", action="store_true")
    ap.add_argument("--extract-validation", action="store_true")
    args = ap.parse_args()
    out = args.output_dir.resolve()
    stage = out / NAME
    archive = out / (NAME + ".zip")
    if args.stage_only:
        stage_files(stage)
    elif args.archive_only:
        archive_stage(stage, archive)
    elif args.extract_validation:
        target = out / "validation"
        if target.exists():
            raise FileExistsError("One validation extraction already exists")
        with zipfile.ZipFile(archive) as z:
            z.extractall(target)
        print(target / NAME)
    else:
        ap.error("Choose one explicit phase; ZIP is created once after staging acceptance")


if __name__ == "__main__":
    main()

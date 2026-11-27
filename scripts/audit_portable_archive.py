"""Audit the actual ZIP and decoded payloads; never print matched private values."""

import csv
import hashlib
import io
import json
import re
import sqlite3
import subprocess
import threading
import unicodedata
import zipfile
from pathlib import Path

import pyarrow.parquet as pq

from scripts import build_portable_release as build
from scripts.sanitize_portable_release import EMAIL, PHONE

CONTENT = re.compile(r"text|comment|content|title|address|description", re.I)


def contacts(text):
    value = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text))
    return [m.group() for pattern in (EMAIL, PHONE) for m in pattern.finditer(value)]


def original_contacts():
    found = set()
    for p in (build.ROOT / "data/foody").rglob("*.parquet"):
        pf = pq.ParquetFile(p)
        names = [f.name for f in pf.schema_arrow if CONTENT.search(f.name)]
        for batch in pf.iter_batches(batch_size=256, columns=names):
            for values in batch.to_pydict().values():
                for value in values:
                    if isinstance(value, str):
                        found.update(contacts(value))
    p = build.ROOT / "data/foody/rag/reviews_2025_2026.jsonl"
    for line in p.read_text(encoding="utf-8").splitlines():
        found.update(contacts(json.loads(line)["text"]))
    return [x.encode() for x in found]


def audit(extracted):
    archive = build.ARCHIVE
    root_name = build.STAGE.name
    findings = []
    counter = {"files": 0, "dataset_string_values": 0, "dump_copy_rows": 0, "checksum_files": 0}
    secrets = build.private_values()
    sensitive = original_contacts()
    contact_pattern = (
        re.compile(
            rb"(?<![A-Za-z0-9])(?:"
            + b"|".join(re.escape(x) for x in sensitive)
            + rb")(?![A-Za-z0-9])"
        )
        if sensitive
        else None
    )
    model_manifest = json.loads((extracted / "config/portable/model_manifest.json").read_text())
    expected_models = {r["path"]: r for r in model_manifest["files"] if r["bundled"]}
    restricted = {r["sha256"] for r in model_manifest["files"] if not r["bundled"]}
    approved = build.internal_model_approvals()
    verified_internal = []

    def raw_scan(body, path):
        if any(s in body for s in secrets) or re.search(
            rb"(?:AKIA|ASIA)[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----",
            body,
        ):
            findings.append({"path": path, "category": "credential signature"})
        # Restrict contact scans to dataset payloads; legal attribution notices
        # contain public author emails and must retain their license text.
        if "/data/" in "/" + path or path.startswith("models/") or path.endswith(".dump.sql"):
            if contact_pattern and contact_pattern.search(body):
                findings.append({"path": path, "category": "original contact signature"})

    def text_scan(value, path):
        counter["dataset_string_values"] += 1
        if contacts(value):
            findings.append({"path": path, "category": "decoded contact pattern"})

    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP CRC failure")
        names = z.namelist()
        assert len(names) == len(set(names)) and all(
            n.startswith(root_name + "/") and ".." not in Path(n).parts for n in names
        )
        sums = {
            line.split("  ", 1)[1]: line.split("  ", 1)[0]
            for line in z.read(root_name + "/SHA256SUMS.txt").decode().splitlines()
            if line
        }
        actual = {n[len(root_name) + 1 :] for n in names}
        assert actual == set(sums) | {"SHA256SUMS.txt"}
        for info in z.infolist():
            rel = info.filename[len(root_name) + 1 :]
            counter["files"] += 1
            h = hashlib.sha256()
            tail = b""
            if (
                rel in build.PRIVATE_MODELS
                or Path(rel).name.startswith(".env")
                and Path(rel).name != ".env.example"
            ):
                findings.append({"path": rel, "category": "forbidden private artifact"})
            if (
                rel.startswith("models/")
                and Path(rel).suffix
                in {".pt", ".joblib", ".gguf", ".onnx", ".safetensors", ".bin", ".pkl"}
                and rel not in expected_models
            ):
                findings.append({"path": rel, "category": "undeclared model binary"})
            with z.open(info) as stream:
                for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    h.update(block)
                    raw_scan(tail + block, rel)
                    tail = block[-8192:]
            if h.hexdigest() in restricted:
                findings.append(
                    {"path": rel, "category": "restricted artifact hash, including renamed files"}
                )
            if rel in expected_models:
                assert (
                    h.hexdigest() == expected_models[rel]["sha256"]
                    and info.file_size == expected_models[rel]["bytes"]
                )
            if rel in approved:
                assert (
                    h.hexdigest() == approved[rel]["sha256"]
                    and info.file_size == approved[rel]["bytes"]
                )
                verified_internal.append(rel)
            for path, row in approved.items():
                if h.hexdigest() == row["sha256"] and rel != path:
                    findings.append(
                        {"path": rel, "category": "unexpected duplicate authorized model"}
                    )
            if rel in sums:
                assert h.hexdigest() == sums[rel]
                counter["checksum_files"] += 1
            file = extracted / rel
            assert file.is_file() and build.digest(file) == h.hexdigest()
            if rel.startswith("data/"):
                if file.suffix == ".jsonl":
                    with z.open(info) as stream:
                        for line in io.TextIOWrapper(stream, encoding="utf-8"):
                            r = json.loads(line)
                            text_scan(r.get("text", ""), rel)
                elif file.suffix == ".csv":
                    with z.open(info) as stream:
                        for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")):
                            for key, value in row.items():
                                if CONTENT.search(key) and isinstance(value, str):
                                    text_scan(value, rel)
                elif file.suffix == ".parquet":
                    # Extraction equality was SHA-verified against this exact ZIP.
                    pf = pq.ParquetFile(file)
                    columns = [f.name for f in pf.schema_arrow if CONTENT.search(f.name)]
                    for batch in pf.iter_batches(batch_size=256, columns=columns):
                        for values in batch.to_pydict().values():
                            for value in values:
                                if isinstance(value, str):
                                    text_scan(value, rel)
        # Custom PostgreSQL dumps are internally compressed. Scan their decoded
        # SQL COPY payload, not only their outer ZIP/compressed byte signatures.
        proc = subprocess.Popen(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--label",
                "com.docker.compose.project=foody-portable-release-tools",
                "-i",
                "--entrypoint",
                "pg_restore",
                "postgres:17.11-alpine3.23",
                "--file=-",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        writer_errors = []

        def feed():
            try:
                with z.open(root_name + "/bootstrap/foody.dump") as source:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        proc.stdin.write(block)
                proc.stdin.close()
            except Exception as e:
                writer_errors.append(type(e).__name__)

        thread = threading.Thread(target=feed, daemon=True)
        thread.start()
        columns = None
        tail = b""
        for line in proc.stdout:
            raw_scan(tail + line, "bootstrap/foody.dump.sql")
            tail = line[-8192:]
            text = line.decode("utf-8", errors="strict").rstrip("\n")
            if text.startswith("COPY "):
                m = re.search(r"\((.+)\) FROM stdin;", text)
                columns = [c.strip().strip('"') for c in m[1].split(",")] if m else None
            elif text == "\\.":
                columns = None
            elif columns is not None:
                counter["dump_copy_rows"] += 1
                for name, value in zip(columns, text.split("\t"), strict=False):
                    if CONTENT.search(name):
                        text_scan(value, "bootstrap/foody.dump.sql:" + name)
        thread.join()
        _stderr = proc.stderr.read()
        status = proc.wait()
        assert status == 0 and not writer_errors, ("dump decoder failed", status)
    excluded = set(
        json.loads(
            (build.ROOT / "reports/portable_release/privacy_rag_derivation.json").read_text()
        )["withheld_contact_ids"]
    )
    stores = [
        extracted / "data/foody/lexical_index_review_2025_2026",
        extracted / "data/foody/vector_store_review_2025_2026",
    ]
    for store in stores:
        for file in store.rglob("*"):
            if not file.is_file():
                continue
            tail = b""
            with file.open("rb") as stream:
                for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                    if any(rid.encode() in tail + block for rid in excluded):
                        findings.append(
                            {
                                "path": str(file.relative_to(extracted)),
                                "category": "excluded ID recoverable in physical RAG store",
                            }
                        )
                    tail = block[-8192:]
    index = build.index_audit(extracted)
    with sqlite3.connect(
        "file:" + str((stores[0] / "reviews.sqlite").resolve()) + "?mode=ro", uri=True
    ) as c:
        for contact in sensitive:
            term = '"' + contact.decode().replace('"', '""') + '"'
            if c.execute(
                "SELECT COUNT(*) FROM reviews_fts WHERE reviews_fts MATCH ?", (term,)
            ).fetchone()[0]:
                findings.append(
                    {
                        "path": "BM25 full-text search",
                        "category": "original contact phrase searchable",
                    }
                )
    assert set(approved) == set(verified_internal), "Required authorized models not verified"
    result = {
        "status": "PASS" if not findings else "FAIL",
        "archive_actually_scanned": True,
        "archive_sha256": build.digest(archive),
        "crc": "PASS",
        "safe_single_root": "PASS",
        "authorized_internal_models_verified": verified_internal,
        "unapproved_models_absent": True,
        "private_signature_count_checked": len(secrets),
        "original_contact_signatures_checked": len(sensitive),
        "decoded_custom_dump_scanned": True,
        "extracted_bytes_match_archive": True,
        "excluded_ids_physically_absent_from_rag_stores": not any(
            "excluded ID" in r["category"] for r in findings
        ),
        "index_snapshot": index,
        "counts": counter,
        "findings": findings,
    }
    build.write(build.ROOT / "reports/portable_release/final_archive_security_audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in ("findings", "index_snapshot")}))
    if findings:
        raise ValueError("Privacy/security findings exist; no private matching values were logged")
    return result


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--extracted", type=Path, required=True)
    a = p.parse_args()
    audit(a.extracted.resolve())

"""Read-only commit-content and history guard. Findings never print secret values."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = {
    "aws_access_key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "hugging_face_token": re.compile(rb"\bhf_[A-Za-z0-9]{20,}\b"),
    "github_token": re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "credential_url": re.compile(
        rb"""(?i)\b(?:postgres(?:ql)?|snowflake)://[^:\s'"]+:([^@\s'"]{8,})@"""
    ),
    "credential_assignment": re.compile(
        rb"""(?i)\b(?:AWS_SECRET_ACCESS_KEY|AWS_SESSION_TOKEN|SNOWFLAKE_PASSWORD|WANDB_API_KEY|HF_TOKEN|HUGGINGFACE_HUB_TOKEN|POSTGRES_PASSWORD|DATABASE_PASSWORD|DB_PASSWORD|FOODY_ORDERING_OPERATOR_TOKEN|FOODY_PUBLIC_ORDERING_CODE|FOODY_PUBLIC_TRACKING_KEY)[ \t]*["']?[ \t]*[:=][ \t]*["']?([A-Za-z0-9/+_.!@#$%=-]{16,})["']?"""
    ),
}
PRUNED = {
    ".git",
    ".venv",
    ".venv-ci",
    ".venv-dbt",
    "__pycache__",
    "node_modules",
    "logs",
    "state",
    "outputs",
    "dist",
    "mlruns",
    "mlartifacts",
    ".pytest_cache",
    ".ruff_cache",
    "target",
    "dbt_packages",
}
SECRET_NAMES = re.compile(r"(SECRET|PASSWORD|TOKEN|API_KEY|ACCESS_KEY|ORDERING_CODE|TRACKING_KEY)", re.I)


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=check).stdout


def repository_exists():
    result = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return result.returncode == 0 and Path(result.stdout.strip()).resolve() == ROOT


def local_candidates():
    files = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [
            x
            for x in dirs
            if x not in PRUNED and not (Path(folder) == ROOT and x in {"models", "data", "wandb"})
        ]
        files.extend(str((Path(folder) / n).relative_to(ROOT)).replace("\\", "/") for n in names)
    if not files:
        return []
    if repository_exists():
        # Use the genuine checkout's rules without creating any Git metadata.
        result = subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "--no-index", "-z", "--stdin"],
            input=b"\0".join(x.encode() for x in files) + b"\0",
            capture_output=True,
        )
        if result.returncode not in (0, 1):
            raise RuntimeError("Git ignore matching failed")
        ignored = set(result.stdout.decode().split("\0"))
    else:
        # This is only a source preview, never a substitute for a real Git audit.
        from pathspec import GitIgnoreSpec

        policy = ROOT / ".gitignore"
        lines = policy.read_text(encoding="utf-8-sig").splitlines() if policy.exists() else []
        ignored = set(GitIgnoreSpec.from_lines(lines).match_files(files))
    return sorted(set(files) - ignored)


def private_path(name):
    p = Path(name)
    parts = {x.lower() for x in p.parts}
    base = p.name.lower()
    if base.startswith(".env"):
        return not base.endswith(".example") and base != ".env.example"
    if p.as_posix().startswith(
        ("experiments/runs/", "experiments/runtime/", "experiments/datasets/private/")
    ):
        return True
    roots = {
        "models",
        "data",
        "wandb",
        "logs",
        "dist",
        "state",
        "outputs",
        ".aws",
        ".venv",
        ".venv-ci",
        ".venv-dbt",
    }
    private_parts = {
        "dist",
        "state",
        "outputs",
        ".aws",
        "docker-volumes",
        "volumes",
        "checkpoints",
        "predictions",
        "vector_store",
        ".venv",
        ".venv-ci",
        ".venv-dbt",
        "target",
        "dbt_packages",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
    }
    suffixes = {
        ".bin",
        ".npy",
        ".npz",
        ".pkl",
        ".pickle",
        ".pt",
        ".pth",
        ".ckpt",
        ".gguf",
        ".safetensors",
        ".joblib",
        ".onnx",
        ".dump",
        ".sqlite",
        ".sqlite3",
        ".db",
        ".zip",
        ".pem",
        ".p8",
        ".key",
        ".parquet",
        ".arrow",
        ".vhdx",
        ".pyc",
        ".pyo",
    }
    return (
        bool(p.parts and p.parts[0].lower() in roots)
        or bool(parts & private_parts)
        or p.suffix.lower() in suffixes
    )


def known_private_values():
    values = set()
    for path in [*ROOT.glob(".env*"), ROOT / "logs/.env.wandb"]:
        if not path.is_file() or path.name.endswith(".example"):
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            if SECRET_NAMES.search(key) and len(value) >= 8 and "${" not in value:
                values.add(value.encode())
    return values


def scan_bytes(content, known=()):
    found = []
    for name, pattern in PATTERNS.items():
        matches = list(pattern.finditer(content))
        if name == "credential_url":
            matches = [
                m
                for m in matches
                if b"${" not in m.group(1)
                and m.group(1).lower()
                not in {
                    b"password",
                    b"placeholder",
                    b"change-me",
                    b"read-only-password",
                    b"foody_local_demo",
                }
            ]
        if name == "credential_assignment":
            matches = [m for m in matches if content[max(0, m.start() - 2) : m.start()] != b"${"]
        if matches:
            found.append(name)
    if any(value in content for value in known):
        found.append("configured_private_credential_value")
    return sorted(set(found))


def scan_history_blob(oid, known):
    """Bounded memory even if old commits accidentally contain large binaries."""
    issues = set()
    overlap = max([4096, *(len(value) + 256 for value in known)])
    tail = b""
    with subprocess.Popen(
        ["git", "-C", str(ROOT), "cat-file", "blob", oid], stdout=subprocess.PIPE
    ) as process:
        while chunk := process.stdout.read(1024 * 1024):
            data = tail + chunk
            issues.update(scan_bytes(data, known))
            tail = data[-overlap:]
        if process.wait() != 0:
            raise RuntimeError("Git history object could not be read")
    return sorted(issues)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args()
    has_git = repository_exists()
    known = known_private_values()
    findings = []
    candidates = local_candidates()
    tracked = git("ls-files", "-z").decode().split("\0") if has_git else []
    staged = (
        git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
        if has_git
        else []
    )
    selected = sorted(set(filter(None, staged if args.staged else candidates + tracked)))
    rows = []
    for name in selected:
        path = ROOT / name
        if private_path(name):
            # Existing empty directory markers contain no private artifact bytes.
            if path.name == ".gitkeep" and not path.is_symlink():
                marker = (
                    git("show", ":" + name)
                    if args.staged
                    else path.read_bytes()
                    if path.is_file()
                    else None
                )
                if marker == b"":
                    continue
            findings.append({"path": name, "issue": "private_artifact"})
            continue
        if path.is_symlink():
            findings.append({"path": name, "issue": "symlink_requires_review"})
            continue
        if not args.staged and not path.is_file():
            continue
        content = git("show", ":" + name) if args.staged else path.read_bytes()
        for issue in scan_bytes(content, known):
            findings.append({"path": name, "issue": issue})
        if len(content) > 5 * 1024 * 1024:
            findings.append({"path": name, "issue": "over_5MiB_requires_external_artifact"})
        rows.append(
            {"path": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        )
    history_blobs = 0
    shallow = has_git and git("rev-parse", "--is-shallow-repository").strip() == b"true"
    fetched_refs = (
        git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes", "refs/tags")
        .decode()
        .splitlines()
        if has_git
        else []
    )
    if args.history and has_git and not shallow:
        # Scan every reachable blob, including removed files. git cat-file preserves object data.
        objects = git("rev-list", "--objects", "--all").decode().splitlines()
        for entry in objects:
            oid, _, name = entry.partition(" ")
            if git("cat-file", "-t", oid).strip() != b"blob":
                continue
            history_blobs += 1
            for issue in scan_history_blob(oid, known):
                findings.append({"path": name, "object": oid, "issue": issue, "scope": "HISTORY"})
    status = "FAIL" if findings else "PASS"
    report = {
        "candidate_scan": status,
        "repository_metadata": "PRESENT" if has_git else "MISSING",
        "history_scan": (
            "PASS" if not any(x.get("scope") == "HISTORY" for x in findings) else "FAIL"
        )
        if args.history and has_git and not shallow
        else "BLOCKED"
        if not has_git or shallow
        else "NOT_REQUESTED",
        "is_shallow_repository": bool(shallow),
        "history_coverage": "Reachable blobs in fetched local refs only; unfetched, removed and unreachable remote history is not covered",
        "fetched_refs": fetched_refs,
        "tracked_file_count": len(list(filter(None, tracked))),
        "staged_file_count": len(list(filter(None, staged))),
        "history_blobs": history_blobs,
        "candidate_file_count": len(rows),
        "findings": findings,
    }
    out = ROOT / "logs/git_precommit"
    out.mkdir(parents=True, exist_ok=True)
    (out / "candidate_manifest.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (out / "secret_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return (
        1
        if findings
        else 2
        if ((args.history or args.staged) and not has_git or args.history and shallow)
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())

"""Commit guards are tested with synthetic secrets and disposable Git metadata."""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts.ci import commit_guard as guard


@pytest.mark.parametrize(
    "name",
    [
        ".env.local",
        "logs/.env.wandb",
        "models/a.gguf",
        "models/a.pt",
        "experiments/checkpoints/adapter.safetensors",
        "database/foody.dump",
        "dbt/target/manifest.json",
        "experiments/.venv/site-packages/a.py",
        "src/__pycache__/a.pyc",
        "node_modules/library.js",
        "data/cloud_export/orders_canonical.csv",
        "dist/release.zip",
    ],
)
def test_private_artifacts_rejected(name):
    assert guard.private_path(name)


@pytest.mark.parametrize(
    "name", [".env.example", ".env.demo.example", ".env.wandb.example", "src/cloud_foundation.py"]
)
def test_templates_and_source_allowed(name):
    assert not guard.private_path(name)


def test_signatures_detect_tokens_without_revealing_values():
    value = ("hf_" + "x" * 30).encode()
    assert "hugging_face_token" in guard.scan_bytes(value)
    assert "configured_private_credential_value" in guard.scan_bytes(b"copied:" + value, {value})
    assert not guard.scan_bytes(b"password = os.getenv('SNOWFLAKE_PASSWORD')")


def test_git_ignore_policy_excludes_assets_but_retains_code(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    (tmp_path / ".gitignore").write_text(
        (Path(__file__).parents[1] / ".gitignore").read_text(encoding="utf-8-sig")
    )
    for name in [
        "src/a.py",
        "src/models/a.py",
        "dbt/models/marts/a.sql",
        "scripts/wandb/a.py",
        ".env.local",
        ".env.demo.example",
        "asset.gguf",
        "experiments/configs/a.yaml",
        "dist/a.zip",
        "database/a.dump",
        "experiments/datasets/private/a.csv",
    ]:
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture")
    files = guard.local_candidates()
    assert "src/a.py" in files and "experiments/configs/a.yaml" in files
    assert all(
        x in files for x in ["src/models/a.py", "dbt/models/marts/a.sql", "scripts/wandb/a.py"]
    )
    assert ".env.demo.example" in files
    assert not any(
        n in files for n in [".env.local", "asset.gguf", "dist/a.zip", "database/a.dump"]
    )


def test_actions_are_read_only_and_manual_deployment_has_no_execution():
    root = Path(__file__).parents[1]
    # BaseLoader preserves GitHub's YAML 1.2 "on" key.
    ci = yaml.load(
        (root / ".github/workflows/ci.yml").read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader
    )
    assert set(ci["on"]) == {"push", "pull_request", "workflow_dispatch"}
    assert ci["permissions"] == {"contents": "read"}
    manual = yaml.load(
        (root / ".github/workflows/manual-review.yml").read_text(encoding="utf-8-sig"),
        Loader=yaml.BaseLoader,
    )
    assert set(manual["on"]) == {"workflow_dispatch"}
    assert "environment" in manual["jobs"]["authorization-review"]
    commands = " ".join(s.get("run", "") for j in ci["jobs"].values() for s in j["steps"])
    for forbidden in [
        "docker compose up",
        "dbt run ",
        "dbt build",
        "wandb sync",
        "aws s3",
        "snowflake_connection(",
    ]:
        assert forbidden not in commands


def test_staged_blob_is_scanned_even_after_worktree_delete(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    p = tmp_path / "source.txt"
    p.write_text("hf_" + "Z" * 30)
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", "source.txt"], check=True, capture_output=True
    )
    p.unlink()
    monkeypatch.setattr("sys.argv", ["guard", "--staged"])
    assert guard.main() == 1
    result = json.loads((tmp_path / "logs/git_precommit/secret_audit.json").read_text())
    assert result["findings"][0]["issue"] == "hugging_face_token"


def test_empty_environment_value_does_not_consume_next_line():
    assert not guard.scan_bytes(b"AWS_SECRET_ACCESS_KEY=\nAWS_SESSION_TOKEN=\n")
    value = b"z" * 40
    assert "credential_assignment" in guard.scan_bytes(b"WANDB_API_KEY=" + value)


def test_removed_secret_is_found_in_reachable_history(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "ROOT", tmp_path)

    def run(*args):
        return subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    run("init")
    path = tmp_path / "removed.txt"
    path.write_text("hf_" + "Y" * 30)
    run("add", "removed.txt")
    run(
        "-c",
        "user.name=CI",
        "-c",
        "user.email=ci@example.invalid",
        "commit",
        "-m",
        "synthetic fixture",
    )
    run("rm", "removed.txt")
    run(
        "-c",
        "user.name=CI",
        "-c",
        "user.email=ci@example.invalid",
        "commit",
        "-m",
        "remove fixture",
    )
    monkeypatch.setattr("sys.argv", ["guard", "--history"])
    assert guard.main() == 1
    report = json.loads((tmp_path / "logs/git_precommit/secret_audit.json").read_text())
    assert report["history_scan"] == "FAIL"
    assert any(x.get("scope") == "HISTORY" for x in report["findings"])


def test_gitless_preview_never_initializes_repository(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    monkeypatch.setattr(guard, "repository_exists", lambda: False)
    (tmp_path / ".gitignore").write_text("private.txt\n")
    (tmp_path / "private.txt").write_text("fixture")
    (tmp_path / "source.py").write_text("pass\n")

    def forbidden(*args, **kwargs):
        raise AssertionError("Gitless preview must not execute Git initialization")

    monkeypatch.setattr(guard.subprocess, "run", forbidden)
    assert guard.local_candidates() == [".gitignore", "source.py"]
    assert not (tmp_path / ".git").exists()

"""An empty tracked marker is harmless; private content under that name is not."""

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

from scripts.ci import commit_guard as guard


@pytest.mark.parametrize("content,expected", [(b"", 0), (b"private runtime content", 1)])
def test_staged_private_directory_marker_requires_empty_content(
    monkeypatch, tmp_path, content, expected
):
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    monkeypatch.setattr(guard, "repository_exists", lambda: True)
    monkeypatch.setattr(guard, "local_candidates", lambda: [])
    monkeypatch.setattr(guard, "known_private_values", lambda: set())
    monkeypatch.setattr(sys, "argv", ["guard", "--staged"])

    def fake_git(*args, **kwargs):
        if args[0] in {"ls-files", "diff"}:
            return b"state/.gitkeep\0"
        if args[0] == "show":
            return content
        if args[0] == "rev-parse":
            return b"false"
        return b""

    monkeypatch.setattr(guard, "git", fake_git)
    assert guard.main() == expected
    result = json.loads((tmp_path / "logs/git_precommit/secret_audit.json").read_text())
    assert bool(result["findings"]) == bool(expected)


def test_release_requires_main_review_and_fixed_environment_before_write_token():
    workflow = yaml.load(
        (Path(__file__).parents[1] / ".github/workflows/release.yml").read_text(encoding="utf8"),
        Loader=yaml.BaseLoader,
    )
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert set(workflow["on"]["workflow_dispatch"]["inputs"]) == {
        "reviewed_sha",
        "version",
        "confirmation",
    }
    assert workflow["permissions"] == {"contents": "read"}
    validate = workflow["jobs"]["validate"]
    publish = workflow["jobs"]["publish"]
    assert validate["permissions"] == {"contents": "read"}
    assert "refs/heads/main" in validate["if"]
    assert publish["needs"] == "validate"
    assert publish["environment"] == {"name": "foody-release"}
    assert publish["permissions"] == {"contents": "read", "packages": "write"}
    assert "refs/heads/main" in publish["if"]
    assert "vars.FOODY_RELEASE_ENABLED == 'true'" in publish["if"]
    runs = "\n".join(step.get("run", "") for step in validate["steps"])
    assert "^[0-9a-f]{40}$" in runs and "merge-base --is-ancestor" in runs
    assert '"RELEASE $REVIEWED_SHA $VERSION"' in runs
    assert publish["steps"][0]["with"]["ref"] == "${{ needs.validate.outputs.reviewed_sha }}"
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.search(r"@[0-9a-f]{40}$", step["uses"])
            assert "${{ inputs." not in step.get("run", "")
            if "actions/checkout@" in step.get("uses", ""):
                assert step["with"]["persist-credentials"] == "false"

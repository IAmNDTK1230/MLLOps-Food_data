"""The source-only CI sandbox must block real runtime assets and SQLite opens."""

import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_sqlite_native_and_uri_opens_are_denied(request):
    if not request.config.pluginmanager.hasplugin("scripts.ci.safety_plugin"):
        pytest.skip("CI sandbox plugin is required for this policy test")
    for path, uri in [
        (ROOT / "state/llmops.sqlite", False),
        ((ROOT / "state/llmops.sqlite").as_uri() + "?mode=ro", True),
    ]:
        with pytest.raises(AssertionError, match="runtime assets"):
            sqlite3.connect(path, uri=uri)


def test_protected_data_looks_absent_and_cannot_be_read(request):
    if not request.config.pluginmanager.hasplugin("scripts.ci.safety_plugin"):
        pytest.skip("CI sandbox plugin is required for this policy test")
    path = ROOT / "models/ci-must-not-read.bin"
    assert not path.exists()
    with pytest.raises(FileNotFoundError, match="source-only CI"):
        path.read_bytes()

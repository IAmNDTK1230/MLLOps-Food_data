"""Packaging safety checks; no Docker, models, or canonical-data mutations."""

import json

import pytest

from scripts import build_full_demo_package as pack


@pytest.mark.parametrize("name", [".env.local", ".env.demo"])
def test_private_environment_files_never_pass_stage_scan(tmp_path, monkeypatch, name):
    monkeypatch.setattr(pack, "ROOT", tmp_path / "source")
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / name).write_text("PRIVATE=placeholder")
    with pytest.raises(ValueError, match="environment"):
        pack.scan(stage)


def test_secret_value_copied_to_another_filename_is_detected(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    secret = "unit-test-private-value"
    (source / ".env.local").write_text("SNOWFLAKE_PASSWORD=" + secret)
    monkeypatch.setattr(pack, "ROOT", source)
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "report.json").write_text(json.dumps({"value": secret}))
    with pytest.raises(ValueError, match="credential signature"):
        pack.scan(stage)


def test_host_specific_runtime_path_is_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(pack, "ROOT", tmp_path / "source")
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "config.txt").write_text(
        "C:" + chr(92) + "Users" + chr(92) + "Developer" + chr(92) + "models"
    )
    with pytest.raises(ValueError, match="machine-specific path"):
        pack.scan(stage)


def test_research_weights_excluded_but_predictions_and_runtime_weights_retained(tmp_path):
    assert not pack.include(
        tmp_path / "experiments/vlsp2018_absa/phobert/checkpoints/resume.pt", tmp_path
    )
    assert pack.include(tmp_path / "experiments/vlsp2018_absa/phobert/predictions.csv", tmp_path)
    assert pack.include(tmp_path / "models/phobert_absa/absa.pt", tmp_path)


def test_wrong_fresh_dump_checksum_blocks_zip_creation(tmp_path):
    stage = tmp_path / "stage"
    (stage / "reports/cross_chat").mkdir(parents=True)
    (stage / "database").mkdir()
    (stage / "reports/cross_chat/v4_acceptance_report.json").write_text(
        json.dumps({"23_READY_FOR_PORTABLE_PACKAGING": "YES"})
    )
    (stage / "database/snapshot_manifest.json").write_text(
        json.dumps({"status": "PASS", "dump_sha256": "wrong"})
    )
    (stage / "database/foody.dump").write_bytes(b"changed snapshot")
    archive = tmp_path / "final.zip"
    with pytest.raises(ValueError, match="checksum mismatch"):
        pack.archive_stage(stage, archive)
    assert not archive.exists()

"""Model-free release guards; no network, accepted DB or heavyweight inference."""

import json
import sys
import zipfile
from types import SimpleNamespace

import pytest

from scripts import build_portable_release as builder
from src.monitoring.cloud_pipeline import cloud_snapshot
from src.portable import banner, control


def test_local_cloud_preflight_needs_no_cloud_sdk(monkeypatch):
    monkeypatch.setenv("FOODY_PORTABLE_MODE", "local")
    assert control.cloud_preflight()["status"] == "DISABLED"


@pytest.mark.parametrize(
    "database,bucket",
    [("FOODY", "separate-bucket"), ("FOODY_PORTABLE", "foody-intelligence-aip491-cloud-2026")],
)
def test_accepted_cloud_resources_fail_before_sdk_import(monkeypatch, database, bucket):
    monkeypatch.setenv("FOODY_PORTABLE_MODE", "cloud")
    monkeypatch.setenv("SNOWFLAKE_DATABASE", database)
    monkeypatch.setenv("FOODY_S3_BUCKET", bucket)
    monkeypatch.setenv("FOODY_S3_PREFIX", "foody-portable")
    with pytest.raises(control.PortableConfigurationError, match="blocked"):
        control.cloud_preflight()


def test_missing_cloud_config_lists_keys_only(monkeypatch):
    monkeypatch.setenv("FOODY_PORTABLE_MODE", "cloud")
    monkeypatch.setenv("SNOWFLAKE_DATABASE", "FOODY_PORTABLE")
    monkeypatch.setenv("FOODY_S3_BUCKET", "independent-bucket")
    monkeypatch.setenv("FOODY_S3_PREFIX", "foody-portable")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    with pytest.raises(control.PortableConfigurationError, match="AWS_ACCESS_KEY_ID"):
        control.cloud_preflight()


def test_accepted_snowflake_account_rejected_before_network(monkeypatch):
    monkeypatch.setenv("FOODY_PORTABLE_MODE", "cloud")
    monkeypatch.setenv("SNOWFLAKE_DATABASE", "FOODY_PORTABLE")
    monkeypatch.setenv("FOODY_S3_BUCKET", "independent-bucket")
    monkeypatch.setenv("FOODY_S3_PREFIX", "foody-portable")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "MRJDRTB-FOODY-SYDNEY")
    with pytest.raises(control.PortableConfigurationError, match="account is blocked"):
        control.cloud_preflight()


def test_missing_private_model_is_explicit_and_not_created(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "config/portable"
    folder.mkdir(parents=True)
    (folder / "model_manifest.json").write_text(
        json.dumps(
            {
                "files": [
                    {
                        "path": "models/phobert_absa/absa.pt",
                        "bytes": 10,
                        "sha256": "0" * 64,
                        "bundled": False,
                    }
                ]
            }
        )
    )
    r = control.models()
    assert r["status"] == "FAIL" and r["missing"] == ["models/phobert_absa/absa.pt"]
    assert not (tmp_path / "models").exists()


def test_wrong_model_version_is_never_replaced(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config/portable").mkdir(parents=True)
    (tmp_path / "models").mkdir()
    weight = tmp_path / "models/model.onnx"
    weight.write_bytes(b"preserved")
    (tmp_path / "config/portable/model_manifest.json").write_text(
        json.dumps({"files": [{"path": "models/model.onnx", "bytes": 1, "sha256": "0" * 64}]})
    )
    assert (
        control.models()["wrong_version"] == ["models/model.onnx"]
        and weight.read_bytes() == b"preserved"
    )


def test_local_banner_and_cloud_status_cannot_imply_success(monkeypatch):
    messages = []
    monkeypatch.setenv("FOODY_PORTABLE", "true")
    monkeypatch.setenv("FOODY_PORTABLE_MODE", "local")
    monkeypatch.setitem(sys.modules, "streamlit", SimpleNamespace(info=messages.append))
    banner.show()
    assert messages == ["LOCAL DEMO — Cloud synchronization disabled."]
    r = cloud_snapshot()
    assert r["status"] == "DISABLED" and not r["configured"] and r["last_success_utc"] is None


def test_airflow_running_http_is_insufficient(monkeypatch):
    monkeypatch.setattr(
        control,
        "http",
        lambda _: {
            "metadatabase": {"status": "healthy"},
            "scheduler": {"status": "unhealthy"},
            "triggerer": {"status": "healthy"},
        },
    )
    with pytest.raises(AssertionError):
        control.service_health("airflow")


def test_archive_scan_rejects_restricted_weights_and_private_env(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "STAGE", tmp_path / "Foody_Intelligence_Portable_Demo")
    monkeypatch.setattr(builder, "ARCHIVE", tmp_path / "release.zip")
    monkeypatch.setattr(builder, "private_values", lambda: [])
    with zipfile.ZipFile(builder.ARCHIVE, "w") as z:
        z.writestr("Foody_Intelligence_Portable_Demo/models/phobert_absa/absa.pt", b"test")
        z.writestr("Foody_Intelligence_Portable_Demo/.env.portable", "PRIVATE=unit-test")
    with pytest.raises(ValueError, match="security scan"):
        builder.scan_zip()


def test_archive_scan_detects_secret_under_another_filename(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "STAGE", tmp_path / "Foody_Intelligence_Portable_Demo")
    monkeypatch.setattr(builder, "ARCHIVE", tmp_path / "release.zip")
    monkeypatch.setattr(builder, "private_values", lambda: [b"unique-test-secret-value"])
    with zipfile.ZipFile(builder.ARCHIVE, "w") as z:
        z.writestr("Foody_Intelligence_Portable_Demo/report.txt", "unique-test-secret-value")
    with pytest.raises(ValueError, match="security scan"):
        builder.scan_zip()


def test_internal_authorization_still_rejects_wrong_checkpoint(monkeypatch, tmp_path):
    import hashlib

    model = "models/phobert_absa/absa.pt"
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "STAGE", tmp_path / "Foody_Intelligence_Portable_Demo")
    monkeypatch.setattr(builder, "ARCHIVE", tmp_path / "release.zip")
    monkeypatch.setattr(builder, "private_values", lambda: [])
    monkeypatch.setattr(
        builder,
        "internal_model_approvals",
        lambda: {model: {"bytes": 4, "sha256": hashlib.sha256(b"good").hexdigest()}},
    )
    with zipfile.ZipFile(builder.ARCHIVE, "w") as z:
        z.writestr("Foody_Intelligence_Portable_Demo/" + model, b"evil")
    with pytest.raises(ValueError, match="security scan"):
        builder.scan_zip()

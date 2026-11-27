"""Verify the no-pack PowerShell workflow; tiny fixtures contain no real models."""

import hashlib
import json
import shutil

from scripts.audit_portable_blockers import PS, accepted_snapshot, execute
from scripts.build_portable_release import ROOT, STAGE, write


def main():
    before = accepted_snapshot()
    checks = {}
    r = execute(
        [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", STAGE / "06_INSTALL_MODELS.ps1"]
    )
    checks["actual_22_file_default_verification"] = (
        r.returncode == 0 and "All bundled local AI models match" in r.stdout
    )
    folder = ROOT / "logs/internal_bundle_fixture"
    folder.mkdir(exist_ok=False)
    for name in ["portable_common.ps1", "01_SETUP.ps1", "06_INSTALL_MODELS.ps1", ".env.example"]:
        shutil.copy2(STAGE / name, folder / name)
    row = {
        "path": "models/phobert_absa/absa.pt",
        "bytes": 4,
        "sha256": hashlib.sha256(b"good").hexdigest(),
        "bundled": True,
    }
    write(
        folder / "config/portable/model_manifest.json",
        {"files": [row], "private_pack_required": False},
    )

    def call(name, *args):
        return execute(
            [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", folder / name, *args],
            cwd=folder,
        )

    r = call("06_INSTALL_MODELS.ps1")
    checks["missing_bundled_model_rejected"] = (
        r.returncode != 0
        and "Missing: models/phobert_absa/absa.pt" in r.stderr
        and "Re-extract" in r.stderr
    )
    r = call("01_SETUP.ps1", "-Mode", "Local", "-SkipBuild")
    checks["setup_missing_model_fails_before_start"] = (
        r.returncode != 0
        and "Missing: models/phobert_absa/absa.pt" in r.stderr
        and "No separate private model pack" in r.stderr
    )
    model = folder / row["path"]
    model.parent.mkdir(parents=True)
    model.write_bytes(b"evil")
    r = call("06_INSTALL_MODELS.ps1")
    checks["wrong_same_size_model_rejected"] = r.returncode != 0 and "Wrong version:" in r.stderr
    model.write_bytes(b"good")
    r = call("06_INSTALL_MODELS.ps1")
    checks["synthetic_verify_success_without_pack_argument"] = r.returncode == 0
    stamp = model.stat().st_mtime_ns
    r = call("06_INSTALL_MODELS.ps1")
    checks["repeat_verification_does_not_replace_file"] = (
        r.returncode == 0 and model.stat().st_mtime_ns == stamp
    )
    after = accepted_snapshot()
    checks["accepted_deployment_and_volumes_unchanged"] = before == after
    result = {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "external_model_pack_required": False,
        "actual_default_script_model_count": 22,
        "synthetic_fixtures_only_for_negative_checks": True,
        "accepted_preservation": after,
    }
    write(ROOT / "reports/portable_release/internal_bundle_workflow.json", result)
    print(json.dumps({"status": result["status"], "checks": checks}))
    assert all(checks.values())


if __name__ == "__main__":
    main()

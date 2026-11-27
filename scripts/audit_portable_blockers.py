"""Read-only candidate audit and tiny synthetic installer tests; never rebuild ZIP.

Real restricted models are hashed as bytes only, never loaded or copied. Fixture
scripts come from the delivered archive, not a modified replacement installer.
"""

import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

from scripts.build_portable_release import ARCHIVE, ROOT, STAGE, digest, write

OUT = ROOT / "reports/portable_release"
FIXTURE = ROOT / "logs/portable_internal_final_zip"
PS = Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def environment():
    # Python-launched Windows PowerShell must discover its own 5.1 modules;
    # inheriting a PS7-only PSModulePath hides Get-FileHash in the harness.
    return {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("AWS_", "SNOWFLAKE_", "FOODY_", "PORTABLE_", "COMPOSE_", "DBT_"))
        and k.upper() not in {"PSMODULEPATH", "PSMODULEANALYSISCACHEPATH"}
    }


def execute(args, env=None, cwd=None):
    return subprocess.run(
        [str(x) for x in args],
        env=env or environment(),
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def docker(*args):
    result = execute(["docker", *args])
    if result.returncode:
        raise RuntimeError("Docker metadata/read-only operation failed; details suppressed")
    return result.stdout


def accepted_snapshot():
    names = [
        "foody-full-demo-" + s + "-1"
        for s in [
            "postgres",
            "qwen",
            "rag-backend",
            "streamlit",
            "ordering-web",
            "prometheus",
            "grafana",
            "airflow",
        ]
    ]
    inspected = json.loads(docker("inspect", *names))
    containers = [
        {
            "id": r["Id"],
            "name": r["Name"],
            "image": r["Image"],
            "started": r["State"]["StartedAt"],
            "running": r["State"]["Running"],
            "volumes": sorted(m["Name"] for m in r["Mounts"] if m["Type"] == "volume"),
        }
        for r in inspected
    ]
    assert all(r["running"] for r in containers), "An accepted service is not running"
    fingerprints = {}
    for table, key in [
        ("fact_order", "order_id"),
        ("fact_review_v2", "review_id"),
        ("fact_review_aspect", "review_id"),
    ]:
        sql = f"BEGIN READ ONLY; SELECT json_build_object('rows',COUNT(*),'md5',md5(string_agg(md5(to_jsonb(t)::text),'' ORDER BY t.{key},to_jsonb(t)::text))) FROM {table} t; ROLLBACK;"
        fingerprints[table] = json.loads(
            docker(
                "exec",
                names[0],
                "psql",
                "-U",
                "foody",
                "-d",
                "foody",
                "-Atq",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                sql,
            )
        )
    return {
        "containers": containers,
        "canonical_fingerprints": fingerprints,
        "volumes": sorted(docker("volume", "ls", "-q").splitlines()),
    }


def fixture_scripts(z, folder):
    folder.mkdir(parents=True, exist_ok=False)
    for name in [
        "portable_common.ps1",
        "01_SETUP.ps1",
        "06_INSTALL_MODELS.ps1",
        "07_CLOUD_PREPARE.ps1",
        ".env.example",
        "docker-compose.portable.yml",
    ]:
        (folder / name).write_bytes(z.read(STAGE.name + "/" + name))
    (folder / "bootstrap").mkdir()
    (folder / "bootstrap/cloud_owner_template.sql").write_bytes(
        z.read(STAGE.name + "/bootstrap/cloud_owner_template.sql")
    )


def installer_tests(z):
    # Never remove a prior test folder, and never use the real model manifest for
    # a copying test. Synthetic payloads are deliberately only a few bytes long.
    if FIXTURE.exists():
        raise FileExistsError("Review existing tiny fixtures before rerunning this audit")
    FIXTURE.mkdir()
    tests = {}
    rows = []
    payloads = {
        name: ("SYNTHETIC_FIXTURE_ONLY_" + name).encode()
        for name in ["absa.pt", "relevance.joblib"]
    }
    for name, body in payloads.items():
        rows.append(
            {
                "path": "models/phobert_absa/" + name,
                "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "bundled": False,
            }
        )

    def prepare(case, pack_kind):
        folder = FIXTURE / case
        fixture_scripts(z, folder)
        write(folder / "config/portable/model_manifest.json", {"files": rows})
        pack = folder / "synthetic pack"
        pack.mkdir()
        if pack_kind != "missing":
            for row in rows:
                path = pack / row["path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                body = payloads[path.name]
                if pack_kind == "wrong" and path.name == "absa.pt":
                    body = b"X" * len(body)
                path.write_bytes(body)
        return folder, pack

    def call(folder, script, *args):
        return execute(
            [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", folder / script, *args],
            cwd=folder,
        )

    folder, pack = prepare("missing pack", "missing")
    r = call(folder, "06_INSTALL_MODELS.ps1", "-ModelPackPath", pack)
    tests["missing_pack_rejected"] = (
        r.returncode != 0
        and "Authorized pack missing" in r.stderr
        and not (folder / "models").exists()
    )
    folder, pack = prepare("wrong same size", "wrong")
    r = call(folder, "06_INSTALL_MODELS.ps1", "-ModelPackPath", pack)
    tests["wrong_same_size_hash_rejected"] = (
        r.returncode != 0 and "Wrong model version" in r.stderr and not (folder / "models").exists()
    )
    folder, pack = prepare("valid synthetic pack", "valid")
    r = call(folder, "06_INSTALL_MODELS.ps1", "-ModelPackPath", pack)
    tests["synthetic_install_success"] = r.returncode == 0 and all(
        digest(folder / row["path"]) == row["sha256"] for row in rows
    )
    times = [(folder / row["path"]).stat().st_mtime_ns for row in rows]
    r = call(folder, "06_INSTALL_MODELS.ps1", "-ModelPackPath", pack)
    tests["synthetic_rerun_preserves_files"] = r.returncode == 0 and times == [
        (folder / row["path"]).stat().st_mtime_ns for row in rows
    ]
    conflict = folder / rows[0]["path"]
    conflict.write_bytes(b"PRESERVE_EXISTING_SYNTHETIC_ARTIFACT")
    before = digest(conflict)
    r = call(folder, "06_INSTALL_MODELS.ps1", "-ModelPackPath", pack)
    tests["conflicting_destination_preserved"] = (
        r.returncode != 0
        and "Different installed artifact preserved" in r.stderr
        and digest(conflict) == before
    )
    folder, pack = prepare("missing required setup models", "missing")
    r = call(folder, "01_SETUP.ps1", "-Mode", "Local", "-SkipBuild")
    tests["setup_missing_models_fails_clearly"] = (
        r.returncode != 0
        and all("Missing: " + row["path"] in r.stderr for row in rows)
        and "06_INSTALL_MODELS.ps1" in r.stderr
    )
    assert all(tests.values()), (
        "A synthetic installer/setup check failed; no real model payload was logged"
    )
    return {
        "status": "PASS",
        "tests": tests,
        "real_private_weights_copied": 0,
        "real_model_inference_executed": False,
        "test_payloads": "Tiny synthetic fixtures; not a real private-pack installation",
    }, folder


def mode_guards(z, folder):
    # The setup fixture generated only new throwaway local passwords. No accepted
    # configuration or credentials are read by these PowerShell scripts.
    script = folder / "check modes.ps1"
    script.write_text(
        """
. (Join-Path $PSScriptRoot 'portable_common.ps1')
$cfg=Read-PortableConfig
$cfg['PORTABLE_MODE']='local';$cfg['PORTABLE_CLOUD_WRITES']='true';$cfg['PORTABLE_CROSS_BACKEND']='snowflake'
foreach($k in @('AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN','SNOWFLAKE_ACCOUNT','SNOWFLAKE_USER','SNOWFLAKE_PASSWORD')){$cfg[$k]='SYNTHETIC_ONLY';[Environment]::SetEnvironmentVariable($k,'INHERITED_SYNTHETIC_ONLY','Process')}
Save-PortableConfig $cfg
$local=Invoke-PortableCompose -DockerArgs @('config','--format','json') -Capture | ConvertFrom-Json
$checks=@{}
foreach($name in @('rag-backend','streamlit','ordering-web','airflow','data-init')){
 $e=$local.services.PSObject.Properties[$name].Value.environment
 $checks[$name+'_credentials_empty']=([string]$e.AWS_ACCESS_KEY_ID -eq '' -and [string]$e.AWS_SECRET_ACCESS_KEY -eq '' -and [string]$e.SNOWFLAKE_ACCOUNT -eq '' -and [string]$e.SNOWFLAKE_PASSWORD -eq '')
 $checks[$name+'_writes_disabled']=($e.FOODY_LIVE_EVENT_SYNC_ENABLED -eq 'false' -and $e.FOODY_CLOUD_INCREMENTAL_ENABLED -eq 'false' -and $e.FOODY_CLOUD_DBT_ENABLED -eq 'false' -and $e.AWS_EC2_METADATA_DISABLED -eq 'true')
}
$checks['parent_environment_restored']=($env:AWS_ACCESS_KEY_ID -eq 'INHERITED_SYNTHETIC_ONLY')
$checks['service_dns_postgres']=($local.services.'rag-backend'.environment.FOODY_DATABASE_URL -match '@postgres:5432/')
$cfg['PORTABLE_MODE']='cloud';$cfg['PORTABLE_CLOUD_WRITES']='false';$cfg['FOODY_S3_BUCKET']='portable-synthetic-only';$cfg['SNOWFLAKE_DATABASE']='FOODY_PORTABILITY_QA'
Save-PortableConfig $cfg
$cloud=Invoke-PortableCompose -DockerArgs @('config','--format','json') -Capture | ConvertFrom-Json
$checks['cloud_stays_disabled_without_opt_in']=($cloud.services.airflow.environment.FOODY_CLOUD_INCREMENTAL_ENABLED -eq 'false')
$checks['cloud_isolated_config_rendered']=($cloud.services.airflow.environment.SNOWFLAKE_DATABASE -eq 'FOODY_PORTABILITY_QA' -and $cloud.services.airflow.environment.FOODY_S3_BUCKET -eq 'portable-synthetic-only')
$checks | ConvertTo-Json -Compress
if(@($checks.Values | Where-Object {$_ -ne $true}).Count){exit 1}
""",
        encoding="utf-8-sig",
    )
    r = execute([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script], cwd=folder)
    assert r.returncode == 0, "PowerShell mode isolation check failed; private values suppressed"
    checks = json.loads(r.stdout)
    assert all(checks.values())
    r = execute(
        [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            folder / "07_CLOUD_PREPARE.ps1",
            "-DatabaseName",
            "FOODY",
        ],
        cwd=folder,
    )
    checks["owner_renderer_blocks_accepted_database"] = (
        r.returncode != 0 and "Accepted database FOODY is blocked" in r.stderr
    )
    r = execute(
        [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            folder / "07_CLOUD_PREPARE.ps1",
            "-DatabaseName",
            "FOODY_PORTABILITY_QA",
        ],
        cwd=folder,
    )
    sql = (folder / "diagnostics/cloud_owner_review.sql").read_text(encoding="utf-8")
    checks["owner_sql_is_render_only"] = (
        r.returncode == 0
        and "Rendered only; no SQL executed" in r.stdout
        and "__DATABASE__" not in sql
        and "FOODY.RAW" not in sql
    )
    from src.portable.control import PortableConfigurationError, cloud_preflight

    saved = dict(os.environ)
    try:
        for k in list(os.environ):
            if k.startswith(("AWS_", "SNOWFLAKE_", "FOODY_", "PORTABLE_")):
                del os.environ[k]
        os.environ["FOODY_PORTABLE_MODE"] = "local"
        checks["local_preflight_no_credentials"] = cloud_preflight()["status"] == "DISABLED"
        for label, db, bucket, prefix in [
            ("accepted_database", "FOODY", "synthetic-only", "foody-portable"),
            (
                "accepted_bucket",
                "FOODY_PORTABLE",
                "foody-intelligence-aip491-cloud-2026",
                "foody-portable",
            ),
            ("accepted_account", "FOODY_PORTABLE", "synthetic-only", "foody-portable"),
            ("unsafe_prefix", "FOODY_PORTABLE", "synthetic-only", "production"),
            ("missing_credentials", "FOODY_PORTABLE", "synthetic-only", "foody-portable"),
        ]:
            os.environ.update(
                FOODY_PORTABLE_MODE="cloud",
                SNOWFLAKE_DATABASE=db,
                FOODY_S3_BUCKET=bucket,
                FOODY_S3_PREFIX=prefix,
            )
            if label == "accepted_account":
                os.environ["SNOWFLAKE_ACCOUNT"] = "mrjdrtb-foody-sydney"
            else:
                os.environ.pop("SNOWFLAKE_ACCOUNT", None)
            try:
                cloud_preflight()
                checks[label + "_rejected_offline"] = False
            except PortableConfigurationError as error:
                checks[label + "_rejected_offline"] = (
                    ("account is blocked" in str(error)) if label == "accepted_account" else True
                )
    finally:
        os.environ.clear()
        os.environ.update(saved)
    assert all(checks.values()), "A mode isolation guard failed"
    return {
        "status": "PASS",
        "checks": checks,
        "cloud_network_calls": 0,
        "cloud_sql_executed": 0,
        "limitation": "Role names are account-wide and fixed; use a separately authorized non-production Snowflake account. Same-account role separation is not certified.",
    }


def main():
    before = accepted_snapshot()
    metadata = json.loads((ROOT / "dist/RELEASE_ARCHIVE_METADATA.json").read_text(encoding="utf-8"))
    zip_hash = digest(ARCHIVE)
    assert zip_hash == metadata["sha256"]
    with zipfile.ZipFile(ARCHIVE) as z:
        names = {PurePosixPath(n).relative_to(STAGE.name).as_posix() for n in z.namelist()}
        sums = {
            line.split("  ", 1)[1]: line.split("  ", 1)[0]
            for line in z.read(STAGE.name + "/SHA256SUMS.txt").decode().splitlines()
        }
        assert names == set(sums) | {"SHA256SUMS.txt"}
        for path, expected in sums.items():
            h = hashlib.sha256()
            with z.open(STAGE.name + "/" + path) as f:
                for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
                    h.update(block)
            assert h.hexdigest() == expected, "Archive member checksum mismatch"
        models = json.loads(z.read(STAGE.name + "/config/portable/model_manifest.json"))
        private = []
        assert digest(ROOT / "src/portable/control.py") == sums["src/portable/control.py"]
        assert digest(ROOT / "config/portable/portable_common.ps1") == sums["portable_common.ps1"]
        for row in models["files"]:
            if row["bundled"]:
                assert row["path"] in sums and sums[row["path"]] == row["sha256"]
            else:
                assert row["path"] not in names
                source = ROOT / row["path"]
                assert source.stat().st_size == row["bytes"] and digest(source) == row["sha256"]
                private.append({k: row[k] for k in ["path", "bytes", "sha256"]})
        approved = []
        for row in models["files"]:
            assert row["bundled"]
            if row["path"] in {
                "models/phobert_absa/absa.pt",
                "models/phobert_absa/relevance.joblib",
            }:
                assert digest(ROOT / row["path"]) == row["sha256"]
                approved.append({k: row[k] for k in ["path", "bytes", "sha256"]})
        assert len(approved) == 2 and not private and not models["private_pack_required"]
        required = [
            "Dockerfile.portable",
            "Dockerfile.portable-airflow",
            "docker-compose.portable.yml",
            "docker-compose.portable.gpu.yml",
            ".env.example",
            "requirements-portable-app.lock",
            "requirements-portable-airflow.lock",
            "requirements-portable-dbt.lock",
            "bootstrap/foody.dump",
            "bootstrap/database_manifest.json",
            "bootstrap/10_restore.sh",
            "bootstrap/roles.sql",
            "bootstrap/cloud_owner_template.sql",
            "config/portable/data_manifest.json",
            "config/portable/model_manifest.json",
            "README_START_HERE.md",
            "CLOUD_SETUP_GUIDE.md",
            "TROUBLESHOOTING.md",
            "src/portable/control.py",
            "dags/foody_live_event_export.py",
            "dags/foody_cloud_incremental.py",
            "scripts/run_restricted_dbt.py",
            "devops/prometheus/prometheus.yml",
        ]
        required += [
            "01_SETUP.ps1",
            "02_START.ps1",
            "03_HEALTH_CHECK.ps1",
            "04_STOP.ps1",
            "05_DIAGNOSE.ps1",
            "06_INSTALL_MODELS.ps1",
            "07_CLOUD_PREPARE.ps1",
            "portable_common.ps1",
        ]
        required += [
            "config/portable/distribution_policy.json",
            "models/phobert_absa/absa.pt",
            "models/phobert_absa/relevance.joblib",
            "MODEL_CAPABILITIES.md",
            "CLEAN_MACHINE_ACCEPTANCE_CHECKLIST.md",
        ]
        assert set(required) <= names, "Required runtime artifact absent"
        assert not any(n in names for n in [".env.local", ".env.demo", ".env.portable"])
        db = json.loads(z.read(STAGE.name + "/bootstrap/database_manifest.json"))
        assert sums["bootstrap/foody.dump"] == db["dump_sha256"]
        stage_cfg = STAGE / ".env.example"
        config = json.loads(
            docker(
                "compose",
                "--env-file",
                str(stage_cfg),
                "-f",
                str(STAGE / "docker-compose.portable.yml"),
                "config",
                "--format",
                "json",
            )
        )
        bindings = []
        images = set()
        for service in config["services"].values():
            images.add(service["image"])
            for mount in service.get("volumes", []):
                if mount["type"] != "bind":
                    continue
                source = Path(mount["source"])
                rel = source.relative_to(STAGE).as_posix()
                assert source.exists() and (
                    rel in names or any(n.startswith(rel.rstrip("/") + "/") for n in names)
                ), "A required bind source is not distributable"
                bindings.append(rel)
        example = dict(
            line.split("=", 1)
            for line in z.read(STAGE.name + "/.env.example").decode().splitlines()
            if "=" in line and not line.startswith("#")
        )
        images.update(example[k] for k in ["PORTABLE_BUILD_BASE", "PORTABLE_AIRFLOW_BASE"])
        image_records = []
        for image in sorted(images):
            inspected = execute(["docker", "image", "inspect", image, "--format", "{{.Id}}"])
            image_records.append(
                {
                    "reference": image,
                    "local_image_id": inspected.stdout.strip()
                    if inspected.returncode == 0
                    else None,
                    "local_availability": "PRESENT"
                    if inspected.returncode == 0
                    else "NOT_PRESENT; teammate pull/build required",
                    "external_or_built": "build from included Dockerfile"
                    if image.startswith("foody-portable-")
                    else "external public image; network/pull required on teammate machine",
                    "bundled_in_zip": False,
                }
            )
        write(
            OUT / "portability_dependency_inventory.json",
            {
                "status": "PASS",
                "archive_sha256": zip_hash,
                "verified_archive_checksums": len(sums),
                "required_runtime_files": required,
                "bind_sources": sorted(set(bindings)),
                "images": image_records,
                "models": models,
                "external_dependencies": [
                    "Docker Desktop / WSL2 Linux amd64",
                    "Internet for public image/package build; pinned Python locks included",
                    "Cloud only: separate authorized non-production S3 bucket, Snowflake account/database, runtime users/roles and private credentials",
                    "GPU only: separately verified compatible CUDA image/runtime",
                ],
                "cold_machine_pull_or_build_test": "SKIPPED",
            },
        )
        install = json.loads((OUT / "internal_bundle_workflow.json").read_text(encoding="utf-8"))
        assert install["status"] == "PASS"
        assert digest(STAGE / "06_INSTALL_MODELS.ps1") == sums["06_INSTALL_MODELS.ps1"]
        fixture_scripts(z, FIXTURE)
        folder = FIXTURE
        cfg = dict(
            line.split("=", 1)
            for line in (folder / ".env.example").read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
        for key in [
            "PORTABLE_DB_PASSWORD",
            "PORTABLE_AI_PASSWORD",
            "PORTABLE_GRAFANA_PASSWORD",
            "PORTABLE_AIRFLOW_PASSWORD",
        ]:
            cfg[key] = "SYNTHETIC_ONLY"
        (folder / ".env.portable").write_text(
            "".join(k + "=" + v + "\n" for k, v in cfg.items()), encoding="utf-8"
        )
        modes = mode_guards(z, folder)
    after = accepted_snapshot()
    assert before == after, "Accepted resources changed during audit"
    assert digest(ARCHIVE) == zip_hash, "Delivered ZIP changed during verification"
    result = {
        "status": "PASS",
        "archive_unchanged": True,
        "archive_sha256": zip_hash,
        "authorized_bundled_model_hashes": approved,
        "external_model_pack_required": False,
        "installer": install,
        "mode_guards": modes,
        "preservation": {
            "status": "PASS",
            "accepted_container_count": len(before["containers"]),
            "canonical_fingerprints": after["canonical_fingerprints"],
            "all_volume_names_unchanged": True,
            "accepted_container_ids_images_start_times_unchanged": True,
        },
        "real_phobert_relevance_load_and_forward": json.loads(
            (OUT / "model_load_checks.json").read_text()
        )["status"],
        "separate_machine_startup": "SKIPPED",
        "full_cloud_acceptance": "SKIPPED",
    }
    write(OUT / "remaining_blockers_verification.json", result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "archive_unchanged": True,
                "private_hashes_verified": len(approved),
                "installer_checks": len(install["checks"]),
                "mode_guard_checks": len(modes["checks"]),
                "archive_checksums_verified": len(sums),
                "accepted_preservation": "PASS",
            }
        )
    )


if __name__ == "__main__":
    main()

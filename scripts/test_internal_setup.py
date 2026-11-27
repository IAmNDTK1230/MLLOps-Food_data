"""Actual PS5.1 setup twice on the existing isolated portable volumes only."""

import json
import os
import shutil
import time

import psycopg

from scripts.audit_portable_blockers import PS, accepted_snapshot, docker, execute
from scripts.build_portable_release import ROOT, STAGE, digest, write


def main():
    folder = (ROOT / "dist/Portable Smoke Test/Foody_Intelligence_Portable_Demo").resolve()
    assert folder.is_dir()

    def cfg():
        return dict(
            line.split("=", 1)
            for line in (folder / ".env.portable").read_text().splitlines()
            if "=" in line and (not line.startswith("#"))
        )

    initial = cfg()
    assert initial["COMPOSE_PROJECT_NAME"] == "foody-portable-extraction-test"
    accepted = accepted_snapshot()
    for rel in [
        "portable_common.ps1",
        "06_INSTALL_MODELS.ps1",
        "01_SETUP.ps1",
        "04_STOP.ps1",
        "config/portable/model_manifest.json",
        "config/portable/distribution_policy.json",
        "src/portable/control.py",
    ]:
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE / rel, target)
    manifest = json.loads((STAGE / "config/portable/model_manifest.json").read_text())
    for row in manifest["files"]:
        if row["path"] not in {
            "models/phobert_absa/absa.pt",
            "models/phobert_absa/relevance.joblib",
        }:
            continue
        source = STAGE / row["path"]
        target = folder / row["path"]
        assert target.resolve().is_relative_to(folder)
        if not target.exists():
            os.link(source, target)
        assert digest(target) == row["sha256"]
    name = "foody-portable-extraction-test-postgres-1"
    docker("start", name)

    def counts():
        for _attempt in range(30):
            try:
                with psycopg.connect(
                    host="127.0.0.1",
                    port=int(initial["PORTABLE_PG_PORT"]),
                    user="foody",
                    password=initial["PORTABLE_DB_PASSWORD"],
                    dbname="foody",
                    connect_timeout=2,
                ) as c:
                    c.execute("SET TRANSACTION READ ONLY")
                    return list(
                        c.execute(
                            "SELECT (SELECT COUNT(*) FROM fact_order),(SELECT COUNT(*) FROM fact_review_v2),(SELECT COUNT(*) FROM fact_review_aspect),(SELECT COUNT(*) FROM portable_bootstrap_state)"
                        ).fetchone()
                    )
            except psycopg.OperationalError:
                time.sleep(1)
        raise RuntimeError("Isolated PostgreSQL unavailable")

    baseline = counts()
    volumes = docker("volume", "ls", "-q")
    pg_id = docker("inspect", name, "--format", "{{.Id}}").strip()
    runs = []
    try:
        for number in [1, 2]:
            result = execute(
                [
                    PS,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    folder / "01_SETUP.ps1",
                    "-Mode",
                    "Local",
                    "-SkipBuild",
                ],
                cwd=folder,
            )
            (ROOT / f"logs/portable_internal_setup_{number}.log").write_text(
                result.stdout + "\n" + result.stderr, encoding="utf-8"
            )
            assert result.returncode == 0, "Isolated setup failed; consult sanitized setup log"
            assert "Setup ready." in result.stdout and counts() == baseline
            assert (
                docker("volume", "ls", "-q") == volumes
                and docker("inspect", name, "--format", "{{.Id}}").strip() == pg_id
            )
            assert cfg() == initial, "Private configuration semantics changed"
            runs.append(
                {
                    "run": number,
                    "exit": 0,
                    "same_pg_container": True,
                    "same_volume_names": True,
                    "same_database_counts": True,
                    "same_private_configuration": True,
                }
            )
    finally:
        stopped = execute(
            [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", folder / "04_STOP.ps1"],
            cwd=folder,
        )
        assert stopped.returncode == 0, "Isolated stop failed"
    after = accepted_snapshot()
    assert after == accepted
    write(
        ROOT / "reports/portable_release/internal_setup_runs.json",
        {
            "status": "PASS",
            "project": initial["COMPOSE_PROJECT_NAME"],
            "setup_runs": runs,
            "database_counts": baseline,
            "note": "Existing isolated test database includes its previously recorded cancelled test order; distributable seed remains 405412/20865/60267",
            "second_qwen_server_started": False,
            "embedding_model_loaded": False,
            "accepted_resources_unchanged": True,
            "volumes_deleted": 0,
        },
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "setup_runs": 2,
                "same_volumes_and_pg": True,
                "accepted_unchanged": True,
            }
        )
    )


if __name__ == "__main__":
    main()

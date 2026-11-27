"""Run local source checks and record exact commands/exits. Never push or deploy."""

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "logs/final_ci"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = []

    def run(name, command, blocked=False, stdin=None):
        start = time.monotonic()
        result = subprocess.run(
            command, cwd=ROOT, input=stdin, capture_output=True, encoding="utf-8", errors="replace"
        )
        path = OUT / (name + ".log")
        path.write_text(result.stdout + result.stderr, encoding="utf-8")
        record = {
            "test": name,
            "result": "PASS"
            if result.returncode == 0
            else "BLOCKED"
            if blocked and result.returncode == 2
            else "FAIL",
            "command": command,
            "exit_code": result.returncode,
            "evidence": path.relative_to(ROOT).as_posix(),
            "seconds": round(time.monotonic() - start, 2),
        }
        records.append(record)
        (OUT / "final_results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
        print(json.dumps(record), flush=True)
        return result.returncode

    py = sys.executable
    run(
        "ruff",
        [
            py,
            "-m",
            "ruff",
            "check",
            "src",
            "app",
            "dags",
            "scripts",
            "tests",
            "experiments/scripts",
        ],
    )
    run("compile_configs", [py, "-m", "scripts.ci.compile_configs"])
    run("pytest", [py, "-m", "scripts.ci.run_tests"])
    run("pip_check", [py, "-m", "pip", "check"])
    run("dbt_parse", [py, "-m", "scripts.ci.parse_dbt"])
    run(
        "dbt_compile_canonical",
        [
            py,
            "-m",
            "scripts.ci.parse_dbt",
            "--action",
            "compile",
            "--project",
            "dbt_foody/foody_analytics",
        ],
    )
    run("dbt_contracts", [py, "-m", "scripts.ci.dbt_contracts"])
    run(
        "compose_config",
        [
            "docker",
            "compose",
            "--env-file",
            ".env.demo.example",
            "-f",
            "docker-compose.yml",
            "-f",
            "docker-compose.devops.yml",
            "-f",
            "docker-compose.demo.yml",
            "config",
            "--quiet",
            "--no-env-resolution",
        ],
    )
    run("docker_contexts", [py, "-m", "scripts.ci.docker_static"])
    run("compose_matrix", [py, "-m", "scripts.ci.compose_matrix"])
    run("candidate_secret_scan", [py, "scripts/ci/commit_guard.py"])
    run("git_history_scan", [py, "scripts/ci/commit_guard.py", "--history"], blocked=True)
    engine = run("docker_engine", ["docker", "version", "--format", "{{.Server.Version}}"])
    if engine:
        records[-1]["result"] = "BLOCKED"
        for name, cmd in [
            ("docker_image_build", ["docker", "build", "-f", "Dockerfile.api", "."]),
            (
                "docker_image_smoke",
                ["docker", "run", "--rm", "--network", "none", "<isolated-api-image>"],
            ),
        ]:
            records.append(
                {
                    "test": name,
                    "result": "SKIPPED",
                    "command": cmd,
                    "exit_code": None,
                    "evidence": "logs/final_ci/docker_engine.log",
                    "limitation": "Docker Engine unavailable; command not executed",
                }
            )
    else:
        tag = "foody-ci-api:final-" + str(int(time.time()))
        if (
            run("docker_image_build", ["docker", "build", "-t", tag, "-f", "Dockerfile.api", "."])
            == 0
        ):
            run(
                "docker_image_smoke",
                [
                    "docker",
                    "run",
                    "--rm",
                    "-i",
                    "--network",
                    "none",
                    "--read-only",
                    "--tmpfs",
                    "/tmp:rw,noexec,nosuid,size=64m",
                    "--tmpfs",
                    "/app/logs:rw,mode=1777,size=16m",
                    "-e",
                    "PYTHONDONTWRITEBYTECODE=1",
                    "-e",
                    "WANDB_MODE=disabled",
                    "-e",
                    "HF_HUB_OFFLINE=1",
                    tag,
                    "python",
                    "-",
                ],
                stdin=(ROOT / "scripts/ci/api_image_smoke.py").read_text(),
            )
    run("protected_artifacts", [py, "-m", "scripts.ci.protected_assets", "after"])
    (OUT / "final_results.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    return 1 if any(r["result"] == "FAIL" for r in records) else 0


if __name__ == "__main__":
    raise SystemExit(main())

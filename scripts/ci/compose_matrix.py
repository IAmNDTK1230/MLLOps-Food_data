"""Validate Compose files and record only non-secret service/network diagnostics."""

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def main():
    base = ["docker-compose.yml", "docker-compose.devops.yml", "docker-compose.demo.yml"]
    cases = {
        "demo": (".env.demo.example", base),
        "airflow": (".env.demo.example", base + ["docker-compose.airflow.yml"]),
        "cloud": (
            ".env.demo.example",
            base + ["docker-compose.airflow.yml", "docker-compose.cloud.yml"],
        ),
        "api": (".env.example", ["docker-compose.api.yml"]),
        "portable": ("config/portable/.env.example", ["docker-compose.portable.yml"]),
        "portable_gpu": (
            "config/portable/.env.example",
            ["docker-compose.portable.yml", "docker-compose.portable.gpu.yml"],
        ),
    }
    rows = []
    for name, (template, files) in cases.items():
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("AWS_", "SNOWFLAKE_", "FOODY_", "PORTABLE_", "COMPOSE_"))
        }
        if name.startswith("portable"):
            for line in (ROOT / template).read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    env[key] = value
            for key in [
                "PORTABLE_DB_PASSWORD",
                "PORTABLE_AI_PASSWORD",
                "PORTABLE_GRAFANA_PASSWORD",
                "PORTABLE_AIRFLOW_PASSWORD",
            ]:
                env[key] = "ci-placeholder-only"
        command = ["docker", "compose", "--env-file", template]
        for file in files:
            command += ["-f", file]
        if name in {"airflow", "cloud"}:
            command += ["--profile", "airflow"]
        command += ["config", "--no-env-resolution", "--format", "json"]
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
        row = {
            "case": name,
            "files": files,
            "exit_code": result.returncode,
            "status": "PASS" if result.returncode == 0 else "FAIL",
        }
        if result.returncode == 0:
            config = json.loads(result.stdout)
            services = config["services"]
            row["services"] = sorted(services)
            if name == "demo":
                backend = services["rag-backend"]
                postgres = services["postgres"]
                row["backend_database_hostname"] = urlsplit(
                    backend["environment"]["FOODY_DATABASE_URL"]
                ).hostname
                row["shared_database_network"] = bool(
                    set(backend["networks"]) & set(postgres["networks"])
                )
                assert (
                    row["backend_database_hostname"] == "postgres"
                    and row["shared_database_network"]
                )
        else:
            row["error_category"] = (
                "Compose configuration invalid; no raw environment/config printed"
            )
        rows.append(row)
    out = ROOT / "logs/final_ci"
    out.mkdir(parents=True, exist_ok=True)
    (out / "compose_matrix.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows))
    return 1 if any(r["exit_code"] for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())

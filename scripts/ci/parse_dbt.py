"""Validate both dbt projects offline, with dummy child-only credentials and isolated output."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECTS = ("dbt", "dbt_foody/foody_analytics")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=["parse", "compile"], default="parse")
    parser.add_argument("--project", choices=PROJECTS)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    records = []
    for project in [args.project] if args.project else PROJECTS:
        slug = project.replace("/", "_")
        out = root / "logs/ci_dbt" / slug
        out.mkdir(parents=True, exist_ok=True)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("AWS_", "SNOWFLAKE_", "WANDB_"))
        }
        env.update(
            DBT_SEND_ANONYMOUS_USAGE_STATS="false",
            SNOWFLAKE_ACCOUNT="CI_UNCONFIGURED",
            SNOWFLAKE_USER="CI_UNCONFIGURED",
            SNOWFLAKE_PASSWORD="CI_UNCONFIGURED",
            SNOWFLAKE_DATABASE="FOODY_CI_PARSE_ONLY",
            DBT_LOG_PATH=str(out / "logs"),
            DBT_TARGET_PATH=str(out / "target"),
        )
        command = [
            sys.executable,
            "-m",
            "scripts.ci.dbt_offline_entrypoint",
            args.action,
            "--project-dir",
            str(root / project),
            "--profiles-dir",
            str(root / project),
            "--no-partial-parse",
        ]
        if args.action == "compile":
            command += ["--no-populate-cache", "--no-introspect"]
        result = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=55,
        )
        log = out / (args.action + ".log")
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
        records.append(
            {
                "project": project,
                "action": args.action,
                "command": command,
                "exit_code": result.returncode,
                "evidence": str(log.relative_to(root)),
                "network_denied": True,
            }
        )
        print(json.dumps(records[-1]), flush=True)
    (root / "logs/ci_dbt" / ("results_" + args.action + ".json")).write_text(
        json.dumps(records, indent=2), encoding="utf-8"
    )
    return 1 if any(r["exit_code"] for r in records) else 0


if __name__ == "__main__":
    raise SystemExit(main())

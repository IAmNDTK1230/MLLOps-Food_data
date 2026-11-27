"""One-time additive cloud provisioning with the configured owner's role.

Run from this project after correcting .env.local. Runtime DAGs use restricted roles.
No CSV ingestion, fact reload, canonical identifier changes, or DAG triggers.
"""

import json
import os
from pathlib import Path

import snowflake.connector

ROOT = Path(__file__).resolve().parents[1]


def main():
    from scripts.configure_ai_readonly import read

    for key, value in read(ROOT / ".env.local").items():
        if key.startswith(("AWS_", "SNOWFLAKE_")):
            os.environ[key] = value
    options = {k: os.environ["SNOWFLAKE_" + k.upper()] for k in ("account", "user", "password")}
    if os.getenv("SNOWFLAKE_BOOTSTRAP_ROLE"):
        options["role"] = os.environ["SNOWFLAKE_BOOTSTRAP_ROLE"]
    conn = snowflake.connector.connect(
        **options,
        warehouse="FOODY_WH",
        database="FOODY",
        login_timeout=15,
        network_timeout=15,
        session_parameters={"TIMEZONE": "UTC"},
    )
    try:
        c = conn.cursor()

        def counts():
            return tuple(
                c.execute(
                    "SELECT (SELECT COUNT(*) FROM FOODY.RAW.ORDERS),(SELECT COUNT(*) FROM FOODY.RAW.REVIEWS)"
                ).fetchone()
            )

        before = counts()
        conn.execute_string((ROOT / "sql/snowflake/incremental_event_safety.sql").read_text())
        # Provision roles and preserve existing grants. Only the active six dbt relations move.
        role_sql = (ROOT / "sql/snowflake/incremental_runtime_roles.sql").read_text()
        conn.execute_string(role_sql)
        user = options["user"].replace('"', '""')
        for role in ("FOODY_PIPELINE", "FOODY_DBT", "FOODY_AI_READER"):
            c.execute(f'GRANT ROLE {role} TO USER "{user}"')
        for folder, schema in (("staging", "STAGING"), ("marts", "MART")):
            for path in (ROOT / "dbt_foody/foody_analytics/models" / folder).glob("*.sql"):
                name = path.stem.upper()
                assert name.replace("_", "").isalnum()
                kind = "VIEW" if folder == "staging" else "TABLE"
                c.execute(
                    f"GRANT OWNERSHIP ON {kind} FOODY.{schema}.{name} TO ROLE FOODY_DBT COPY CURRENT GRANTS"
                )
        after = counts()
        if before != after:
            raise RuntimeError("Canonical row counts changed during provisioning")
        result = {
            "status": "PASS",
            "counts_before": before,
            "counts_after": after,
            "runtime_roles": ["FOODY_PIPELINE", "FOODY_DBT", "FOODY_AI_READER"],
            "csv_reloaded": False,
            "dag_manually_triggered": False,
        }
        (ROOT / "reports/implementation/cloud_provisioning.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )
        print(json.dumps(result))
    finally:
        conn.close()


if __name__ == "__main__":
    main()

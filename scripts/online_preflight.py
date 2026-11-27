"""Read-only cloud readiness; never provisions infrastructure or loads data."""

import argparse
import json
import os
from pathlib import Path


def probe():
    result = {
        "s3": {"status": "NOT_CONFIGURED"},
        "snowflake": {"status": "NOT_CONFIGURED"},
    }
    if os.getenv("FOODY_S3_BUCKET"):
        try:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "s3",
                region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION")),
                config=Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 1}),
            )
            # Listing proves read/list permissions only, not writes or Snowflake trust.
            objects = []
            paginator = client.get_paginator("list_objects_v2")
            for page in paginator.paginate(
                Bucket=os.environ["FOODY_S3_BUCKET"],
                Prefix=os.getenv("FOODY_S3_INVENTORY_PREFIX", ""),
                PaginationConfig={"MaxItems": 1000},
            ):
                objects.extend(
                    {"key": o["Key"], "bytes": o["Size"]} for o in page.get("Contents", [])
                )
            result["s3"] = {
                "status": "PASS",
                "operation": "LIST_ONLY",
                "objects": objects,
                "inventory_limit": 1000,
                "possibly_truncated": len(objects) >= 1000,
            }
        except Exception as error:
            result["s3"] = {"status": "FAILED", "error_category": type(error).__name__}
    if (
        os.getenv("SNOWFLAKE_ACCOUNT")
        and os.getenv("SNOWFLAKE_USER")
        and (os.getenv("SNOWFLAKE_PASSWORD") or os.getenv("SNOWFLAKE_PRIVATE_KEY_FILE"))
    ):
        try:
            import snowflake.connector

            values = {
                "account": os.environ["SNOWFLAKE_ACCOUNT"],
                "user": os.environ["SNOWFLAKE_USER"],
            }
            if os.getenv("SNOWFLAKE_PASSWORD"):
                values["password"] = os.environ["SNOWFLAKE_PASSWORD"]
            else:
                values["private_key_file"] = os.environ["SNOWFLAKE_PRIVATE_KEY_FILE"]
                if os.getenv("SNOWFLAKE_PRIVATE_KEY_FILE_PWD"):
                    values["private_key_file_pwd"] = os.environ["SNOWFLAKE_PRIVATE_KEY_FILE_PWD"]
            for field in ("warehouse", "database", "role"):
                if os.getenv("SNOWFLAKE_" + field.upper()):
                    values[field] = os.environ["SNOWFLAKE_" + field.upper()]
            values.update(
                login_timeout=15,
                network_timeout=20,
                session_parameters={
                    "QUERY_TAG": "foody_readonly_preflight",
                    "STATEMENT_TIMEOUT_IN_SECONDS": 20,
                },
            )
            with snowflake.connector.connect(**values) as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT CURRENT_VERSION()")
                    version = cursor.fetchone()[0]
            result["snowflake"] = {
                "status": "PASS",
                "operation": "CONNECTION_SELECT_ONLY",
                "version": version,
                "missing_load_context": [
                    k for k in ("SNOWFLAKE_WAREHOUSE", "SNOWFLAKE_DATABASE") if not os.getenv(k)
                ],
            }
        except Exception as error:
            result["snowflake"] = {
                "status": "FAILED",
                "error_category": type(error).__name__,
                "error_number": getattr(error, "errno", None)
                if isinstance(getattr(error, "errno", None), int)
                else None,
                "account_format": "url"
                if "://" in os.environ["SNOWFLAKE_ACCOUNT"]
                else "identifier",
                "missing_load_context": [
                    k for k in ("SNOWFLAKE_WAREHOUSE", "SNOWFLAKE_DATABASE") if not os.getenv(k)
                ],
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env.local")
    args = parser.parse_args()
    if Path(args.env_file).is_file():
        from dotenv import load_dotenv

        load_dotenv(args.env_file, override=False)
    result = probe()
    print(json.dumps(result, indent=2))
    return 0 if all(r["status"] == "PASS" for r in result.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())

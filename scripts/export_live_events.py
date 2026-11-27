"""Opt-in bounded S3 event publication; does not claim Snowflake or Gold readiness."""

import argparse
import json
from pathlib import Path

from src.ordering.event_export import export_pending
from src.warehouse.loader import connection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if Path(args.env_file).is_file():
        from dotenv import load_dotenv

        load_dotenv(args.env_file, override=False)
    try:
        with connection() as conn:
            result = export_pending(conn, limit=args.limit)
        print(json.dumps(result))
        return 1 if result["status"] == "FAILED" else 0
    except Exception as error:
        print(json.dumps({"status": "FAILED", "error_category": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

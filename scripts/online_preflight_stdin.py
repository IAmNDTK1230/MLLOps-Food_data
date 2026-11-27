"""Read private configuration over stdin, never persist it into a container layer."""

import io
import json
import os
import sys

from dotenv import dotenv_values

from scripts.online_preflight import probe


def main():
    payload = json.load(sys.stdin)
    values = dotenv_values(stream=io.StringIO(payload.get("env_file_text", "")))
    values.update(payload.get("environment", {}))
    for name, value in values.items():
        if name.startswith(("AWS_", "SNOWFLAKE_", "FOODY_S3_")) and value is not None:
            os.environ[name] = value
    result = probe()
    print(json.dumps(result, indent=2))
    return 0 if all(v["status"] == "PASS" for v in result.values()) else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"status": "FAILED", "error_category": type(error).__name__}))
        raise SystemExit(2) from None

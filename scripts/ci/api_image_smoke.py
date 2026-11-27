"""Ephemeral image smoke: API routes load; missing weights produce honest HTTP 503."""

import json
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def main():
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "src.api.app:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--no-access-log",
    ]
    process = subprocess.Popen(command)
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                with urlopen("http://127.0.0.1:8000/openapi.json", timeout=1) as response:
                    schema = json.load(response)
                assert "/predict" in schema["paths"] and "/health" in schema["paths"]
                try:
                    urlopen("http://127.0.0.1:8000/health", timeout=1)
                except HTTPError as error:
                    assert error.code == 503
                    assert "Model unavailable" in error.read().decode()
                else:
                    raise AssertionError("No-model CI image must not claim model readiness")
                print(
                    "API_IMAGE_SMOKE_PASS: API routes load; model readiness correctly unavailable"
                )
                return 0
            except URLError:
                if process.poll() is not None:
                    raise RuntimeError("API exited during startup") from None
                time.sleep(0.2)
        raise TimeoutError("API did not start in 30 seconds")
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())

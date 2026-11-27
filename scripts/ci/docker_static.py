"""Static Docker context inventory. Does not build, create containers or touch volumes."""

import glob
import json
import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    rows = []
    for file in ROOT.glob("Dockerfile*"):
        missing = []
        inputs = []
        for line in file.read_text().splitlines():
            if not line.upper().startswith("COPY "):
                continue
            parts = [p for p in shlex.split(line)[1:] if not p.startswith("--")]
            for source in parts[:-1]:
                inputs.append(source)
                if not glob.glob(str(ROOT / source)):
                    missing.append(source)
        stage_only = file.name in {"Dockerfile.portable", "Dockerfile.portable-airflow"}
        rows.append(
            {
                "file": file.name,
                "COPY_inputs": inputs,
                "missing_inputs": missing,
                "scope": "generated portable release stage" if stage_only else "source root",
                "static_status": "EXTERNAL_RELEASE_CONTEXT"
                if stage_only and missing
                else "FAIL"
                if missing
                else "PASS",
                "build_status": "NOT_EXECUTED",
            }
        )
    out = ROOT / "logs/final_ci"
    out.mkdir(parents=True, exist_ok=True)
    (out / "docker_contexts.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    assert all(r["static_status"] != "FAIL" for r in rows)
    print(
        json.dumps(
            {
                "source_context_status": "PASS",
                "Dockerfiles": len(rows),
                "portable_external_contexts": sum(
                    r["static_status"] == "EXTERNAL_RELEASE_CONTEXT" for r in rows
                ),
                "build_not_implied": True,
            }
        )
    )


if __name__ == "__main__":
    main()

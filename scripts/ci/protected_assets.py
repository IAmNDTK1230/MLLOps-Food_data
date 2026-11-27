"""Read-only hashes of protected artifacts; never deserialize weights or rebuild indexes."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def inventory():
    paths = {
        ROOT / "database/foody.dump",
        ROOT / "dist/Foody_Intelligence_Portable_Demo.zip",
        ROOT / "state/airflow/airflow.db",
        ROOT / "state/airflow.db",
        ROOT / "state/llmops.sqlite",
    }
    for folder in [
        "models",
        "data/foody/vector_store_review_2025_2026",
        "data/foody/lexical_index_review_2025_2026",
        "data/foody/rag",
        "experiments/evaluations",
        "experiments/manifests",
        "reports/defense/figures",
    ]:
        directory = ROOT / folder
        if directory.is_dir():
            paths.update(p for p in directory.rglob("*") if p.is_file())
    rows = []
    for p in sorted(paths):
        if not p.is_file():
            continue
        h = hashlib.sha256()
        with p.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                h.update(block)
        rows.append(
            {
                "path": p.relative_to(ROOT).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": h.hexdigest(),
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["before", "after"])
    args = parser.parse_args()
    out = ROOT / "logs/final_ci"
    out.mkdir(parents=True, exist_ok=True)
    rows = inventory()
    (out / f"protected_{args.phase}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if args.phase == "after":
        before = json.loads((out / "protected_before.json").read_text())
        assert before == rows, "Protected artifact digest changed after final-check baseline"
    prior = ROOT / "logs/git_precommit/protected_assets.json"
    trusted = json.loads(prior.read_text()) if prior.exists() else []
    current = {r["path"]: r for r in rows}
    matches = all(current[t["path"]]["sha256"] == t["sha256"] for t in trusted)
    result = {
        "status": "PASS" if matches else "FAIL",
        "phase": args.phase,
        "files": len(rows),
        "trusted_model_zip_hashes_match": matches,
        "time_scope": "Final-check window; local telemetry had earlier test writes, disclosed separately",
        "live_database_fingerprints": "NOT_QUERIED",
    }
    (out / f"protected_{args.phase}_summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))
    return 0 if matches else 1


if __name__ == "__main__":
    raise SystemExit(main())

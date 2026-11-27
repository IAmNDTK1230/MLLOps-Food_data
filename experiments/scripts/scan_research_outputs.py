"""Scoped secret-leak check. Never print configured secret values."""

import json
import re

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    ROOT,
    write,
)
from experiments.scripts.common import sha as sha


def main():
    secrets = []
    private = ROOT / "logs/.env.wandb"
    if private.exists():
        for line in private.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("WANDB_API_KEY="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    secrets.append(value)
    roots = [
        ROOT / "reports/defense",
        ROOT / "experiments/manifests",
        ROOT / "experiments/configs",
        ROOT / "experiments/scripts",
        ROOT / "scripts/wandb",
    ]
    candidates = []
    for base in roots:
        candidates.extend(
            p
            for p in base.rglob("*")
            if p.is_file() and p.suffix in [".md", ".json", ".csv", ".py", ".txt", ".ipynb"]
        )
    violations = []
    for p in candidates:
        body = p.read_text(encoding="utf-8", errors="replace")
        if any(s in body for s in secrets):
            violations.append(
                {"path": str(p.relative_to(ROOT)), "type": "configured W&B secret present"}
            )
        if re.search(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", body):
            violations.append(
                {
                    "path": str(p.relative_to(ROOT)),
                    "type": "AWS access-key-ID pattern; review required",
                }
            )
    write(
        ROOT / "experiments/manifests/research_output_secret_scan.json",
        {
            "status": "PASS" if not violations else "FAIL",
            "files_scanned": len(candidates),
            "configured_secret_checks": len(secrets),
            "violations": violations,
            "scope": "New research source/config/report/manifest text only; does not certify all historical project files, model memorization or raw private datasets",
            "private_env_uploaded_or_copied": False,
        },
    )
    assert not violations, "Secret scan failed; see paths only in scan receipt"
    print(
        json.dumps({"status": "PASS", "files_scanned": len(candidates), "secrets_displayed": False})
    )


if __name__ == "__main__":
    main()

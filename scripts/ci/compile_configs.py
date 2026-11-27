"""Parse source/configuration without importing apps or executing deployment code."""

import json
from pathlib import Path

import yaml

from scripts.ci.commit_guard import ROOT, local_candidates


def main():
    count = 0
    for name in local_candidates():
        path = ROOT / name
        if path.suffix == ".py":
            source = path.read_text(encoding="utf-8-sig")
            compile(source, name, "exec")
            count += 1
    configs = [
        Path(".pre-commit-config.yaml"),
        Path(".github/dependabot.yml"),
        Path("dbt_foody/foody_analytics/dbt_project.yml"),
        Path("dbt_foody/foody_analytics/profiles.yml"),
        *Path("dbt_foody/foody_analytics/models").rglob("*.yml"),
        *Path(".github/workflows").glob("*.yml"),
        Path("dbt/dbt_project.yml"),
        Path("dbt/profiles.yml"),
        *Path("dbt/models").rglob("*.yml"),
    ]
    for path in configs:
        assert isinstance(yaml.safe_load(path.read_text(encoding="utf-8-sig")), dict), path
    print(
        json.dumps(
            {"Python_compilation": "PASS", "source_files": count, "YAML_configs": len(configs)}
        )
    )


if __name__ == "__main__":
    main()

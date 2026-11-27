"""Offline Jinja/SQLGlot projection and dependency validation against checked-in RAW DDL."""

import json
import re
from graphlib import TopologicalSorter

import sqlglot
import yaml
from jinja2 import Environment, StrictUndefined
from sqlglot import exp
from sqlglot.optimizer.qualify import qualify

from scripts.ci.commit_guard import ROOT
from scripts.ci.parse_dbt import PROJECTS


def raw_contracts():
    result = {}
    for file in ["sql/snowflake/bootstrap.sql", "config/portable/cloud_owner_template.sql"]:
        text = (ROOT / file).read_text(encoding="utf-8-sig")
        text = re.sub(r"\{\{\w+\}\}", "CI", text)
        for match in re.finditer(r"CREATE TABLE IF NOT EXISTS\s+[^;]+?\);", text, re.I | re.S):
            statement = sqlglot.parse_one(match.group(), read="snowflake")
            table = statement.find(exp.Table)
            result[table.name.lower()] = {
                c.name: "UNKNOWN" for c in statement.find_all(exp.ColumnDef)
            }
    return result


def validate_project(project):
    folder = ROOT / project
    sources = yaml.safe_load(
        (folder / "models/staging/sources.yml").read_text(encoding="utf-8-sig")
    )["sources"]
    declared = {t["name"].lower() for s in sources for t in s["tables"]}
    contracts = raw_contracts()
    schemas = {f"source__{name}": contracts[name] for name in declared if name in contracts}
    models = {p.stem: p for p in (folder / "models").rglob("*.sql")}
    dependencies = {
        name: set(re.findall(r"ref\(['\"]([^'\"]+)['\"]\)", p.read_text()))
        for name, p in models.items()
    }
    missing = {d for ds in dependencies.values() for d in ds} - set(models)
    if missing:
        raise ValueError("Missing model dependencies: " + str(sorted(missing)))
    env = Environment(undefined=StrictUndefined)

    def source(group, table):
        if table.lower() not in declared or table.lower() not in contracts:
            raise ValueError("Source lacks checked-in DDL: " + table)
        return "source__" + table.lower()

    env.globals.update(
        ref=lambda name: name,
        source=source,
        config=lambda **kw: "",
        is_incremental=lambda: False,
        this="ci_target",
        env_var=lambda name, default=None: default,
    )
    for path in (folder / "macros").glob("*.sql"):
        module = env.from_string(path.read_text()).module
        for name in dir(module):
            value = getattr(module, name)
            if callable(value):
                env.globals[name] = value
    records = []
    for name in TopologicalSorter(dependencies).static_order():
        rendered = env.from_string(models[name].read_text(encoding="utf-8-sig")).render()
        tree = sqlglot.parse_one(rendered, read="snowflake")
        qualified = qualify(
            tree, dialect="snowflake", schema=schemas, validate_qualify_columns=True
        )
        columns = qualified.named_selects
        if not columns or "*" in columns:
            raise ValueError("Unresolved output columns: " + name)
        schemas[name] = {c: "UNKNOWN" for c in columns}
        records.append(
            {"model": name, "dependencies": sorted(dependencies[name]), "columns": columns}
        )
    return {
        "project": project,
        "status": "PASS",
        "models": records,
        "physical_schema_verification": "NOT_EXECUTED; checked-in DDL only",
    }


def main():
    records = [validate_project(p) for p in PROJECTS]
    out = ROOT / "logs/ci_dbt"
    out.mkdir(parents=True, exist_ok=True)
    (out / "contracts.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "PASS",
                "projects": len(records),
                "models": sum(len(r["models"]) for r in records),
                "mode": "OFFLINE_DDL_PROJECTION_VALIDATION",
            }
        )
    )


if __name__ == "__main__":
    main()

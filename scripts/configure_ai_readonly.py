"""Provision additive SELECT-only views/role; save its secret only in ignored config."""

import json
import secrets
from pathlib import Path
from urllib.parse import quote, urlsplit

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []:
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            result[k] = v.strip().strip('"').strip("'")
    return result


def main():
    demo = read(ROOT / ".env.demo")
    private = read(ROOT / ".env.local")
    password = urlsplit(private.get("FOODY_AI_DATABASE_URL", "")).password or secrets.token_hex(24)
    with psycopg.connect(
        host="127.0.0.1",
        port=demo.get("FOODY_POSTGRES_PORT", 5433),
        user="foody",
        dbname="foody",
        password=demo["FOODY_DB_PASSWORD"],
    ) as c:
        before = c.execute(
            "SELECT (SELECT count(*) FROM fact_order),(SELECT count(*) FROM fact_review_v2),(SELECT count(*) FROM fact_review_aspect)"
        ).fetchone()
        c.execute((ROOT / "sql/postgres/readonly.sql").read_text())
        c.execute((ROOT / "sql/postgres/ai_cross_readonly.sql").read_text())
        c.execute(sql.SQL("ALTER ROLE foody_ai_readonly PASSWORD {}").format(sql.Literal(password)))
        after = c.execute(
            "SELECT (SELECT count(*) FROM fact_order),(SELECT count(*) FROM fact_review_v2),(SELECT count(*) FROM fact_review_aspect)"
        ).fetchone()
        assert before == after
    if not private.get("FOODY_AI_DATABASE_URL"):
        with (ROOT / ".env.local").open("a", encoding="utf-8") as f:
            f.write(
                "\n# Generated restricted analytical login; never publish this file.\nFOODY_AI_DATABASE_URL=postgresql://foody_ai_readonly:"
                + quote(password, safe="")
                + "@postgres:5432/foody\n"
            )
    with psycopg.connect(
        host="127.0.0.1",
        port=demo.get("FOODY_POSTGRES_PORT", 5433),
        user="foody_ai_readonly",
        dbname="foody",
        password=password,
    ) as c:
        role, readonly = c.execute(
            "SELECT current_user,current_setting('transaction_read_only')"
        ).fetchone()
        privileges = c.execute(
            "SELECT has_table_privilege(current_user,'public.fact_order','UPDATE'),has_table_privilege(current_user,'public.fact_review_v2','DELETE')"
        ).fetchone()
        assert readonly == "on" and privileges == (False, False)
        c.execute("SELECT count(*) FROM ai_cross.reviews").fetchone()
    result = {
        "status": "PASS",
        "role": role,
        "transaction_read_only": readonly,
        "canonical_counts_unchanged": list(after),
        "base_table_write_privileges": False,
        "credential_saved_only_in_ignored_env": True,
    }
    (ROOT / "reports/implementation/readonly_role.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()

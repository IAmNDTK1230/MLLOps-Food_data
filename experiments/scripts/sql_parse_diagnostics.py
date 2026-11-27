"""Independent syntax parsing, distinct from SQLite execution/schema validity."""

import json
import logging
import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel, ParseError

from experiments.scripts.common import (
    CAMPAIGN,
    ROOT,
    RUNS,
    finish,
    identity,
    metric,
    run_start,
    sha,
    write,
)


def main():
    logging.getLogger("sqlglot").setLevel(logging.ERROR)
    out = []
    for final in sorted(RUNS.glob("qwen-before-after_*/final_manifest.json")):
        initial = json.loads((final.parent / "initial_manifest.json").read_text(encoding="utf-8"))
        if initial["protocol"].get("dataset") != "sql_weak_v2":
            continue
        result = json.loads(final.read_text(encoding="utf-8"))["results"]
        pred = ROOT / f"experiments/predictions/{CAMPAIGN}/{final.parent.name}.json"
        rows = json.loads(pred.read_text(encoding="utf-8"))
        values = []
        for row in rows:
            text = re.sub(
                r"^```(?:sql)?\s*|\s*```$", "", row["generated_sql"].strip(), flags=re.I
            ).strip()
            valid = False
            single = False
            try:
                trees = [
                    t
                    for t in sqlglot.parse(text, read="sqlite", error_level=ErrorLevel.RAISE)
                    if t is not None
                ]
                valid = bool(trees) and not any(isinstance(t, exp.Command) for t in trees)
                single = (
                    valid
                    and len(trees) == 1
                    and isinstance(trees[0], (exp.Select, exp.Union, exp.Intersect, exp.Except))
                )
            except (ParseError, ValueError, TypeError):
                pass
            values.append(
                {
                    "id": row["id"],
                    "generated_sql_sha256": identity(row["generated_sql"]),
                    "syntax_parse_valid": valid,
                    "single_select_ast": single,
                    "safe_policy_passed": row["safe"],
                    "sqlite_execution_valid": row["syntax_valid"],
                    "execution_correct": row["execution_correct"],
                }
            )
        measured = {
            "source_generation_run_id": final.parent.name,
            "condition": result["condition"],
            "n": len(values),
            "sqlglot_version": sqlglot.__version__,
            "dialect": "sqlite",
            "syntax_parse_rate": sum(v["syntax_parse_valid"] for v in values) / len(values),
            "single_select_ast_rate": sum(v["single_select_ast"] for v in values) / len(values),
            "sqlite_execution_valid_rate": sum(v["sqlite_execution_valid"] for v in values)
            / len(values),
            "execution_correct_rate": sum(v["execution_correct"] for v in values) / len(values),
            "definition": "SQLGlot parse success does not resolve schema names, prove safety, or validate business correctness; SQLite execution-valid is the legacy syntax_valid flag",
        }
        folder, done = run_start(
            "sql-parse-diagnostics",
            {
                "source_generation_run_id": final.parent.name,
                "parser": sqlglot.__version__,
                "dialect": "sqlite",
            },
            {
                "dataset": "sql_weak_v2",
                "source_prediction_sha256": sha(pred),
                "scope": "Post-hoc parsing only; no generation, prompt/reference change or model selection",
            },
        )
        if not done:
            target = ROOT / f"experiments/evaluations/{folder.name}.json"
            write(target, {"metrics": measured, "per_case": values}, immutable=True)
            metric(folder, {k: v for k, v in measured.items() if isinstance(v, (int, float))})
            finish(folder, measured, [target])
        out.append(measured)
    write(ROOT / f"experiments/evaluations/{CAMPAIGN}_sql_syntax_diagnostics_v2.json", out)
    print(
        json.dumps(
            {
                "conditions_parsed": len(out),
                "parser_version": sqlglot.__version__,
                "rates": [
                    {
                        k: r[k]
                        for k in ["condition", "syntax_parse_rate", "sqlite_execution_valid_rate"]
                    }
                    for r in out
                ],
            }
        )
    )


if __name__ == "__main__":
    main()

"""Versioned two-stage proposal: Qwen plan, then independent Qwen SQL.

No compiler output or evaluated answers enter either model prompt. Scope comes
from the trusted resolver. One shared correction budget; production stays opt-in.
The frozen v1 implementation and its evaluation hashes are deliberately untouched.
"""

import json
from time import perf_counter

import sqlglot
from pydantic import ValidationError
from sqlglot import exp

from src.sales.general_sql import (
    COLUMNS,
    METRICS,
    Proposal,
    SemanticPlan,
    SQLModel,
    check_plan,
    semantic_hints,
    validate_proposal,
)

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "mode": {
            "type": "string",
            "enum": ["DYNAMIC_QWEN_SQL", "CLARIFICATION_REQUIRED", "INSUFFICIENT_DATA"],
        },
        "metrics": {
            "type": "array",
            "items": {"type": "string", "enum": list(METRICS)},
            "maxItems": 5,
        },
        "dimensions": {
            "type": "array",
            "items": {"type": "string", "enum": ["restaurant_id", "period"]},
            "maxItems": 2,
        },
        "grain": {"enum": [None, "day", "week", "month"]},
        "sort": {"enum": [None, *METRICS]},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
    },
    "required": ["mode", "metrics", "dimensions", "grain", "sort", "limit"],
    "additionalProperties": False,
}
SQL_SCHEMA = {
    "type": "object",
    "properties": {"sql": {"type": "string", "maxLength": 6000}},
    "required": ["sql"],
    "additionalProperties": False,
}


class JsonClient(SQLModel):
    """Existing server only. Token budget is measured, not guessed from chars."""

    def request(self, system, user, schema, max_tokens):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        start = perf_counter()
        self.last_record = {}
        response = self.session.get(self.url + "/props", timeout=(2, 3))
        response.raise_for_status()
        context = response.json()["default_generation_settings"]["n_ctx"]
        response = self.session.post(
            self.url + "/apply-template",
            json={"messages": messages, "add_generation_prompt": True},
            timeout=(2, 3),
        )
        response.raise_for_status()
        prompt = response.json()["prompt"]
        response = self.session.post(
            self.url + "/tokenize", json={"content": prompt, "add_special": True}, timeout=(2, 3)
        )
        response.raise_for_status()
        tokens = len(response.json()["tokens"])
        self.last_record = {"input_tokens_measured": tokens, "context_tokens": context}
        if tokens + max_tokens + 32 > context:
            raise ValueError("context_budget")
        response = self.session.post(
            self.url + "/v1/chat/completions",
            json={
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "foody_v2", "strict": True, "schema": schema},
                },
                "temperature": 0,
                "seed": 42,
                "max_tokens": max_tokens,
                "cache_prompt": False,
                "stream": False,
            },
            timeout=(3, 45),
        )
        response.raise_for_status()
        result = response.json()
        choice = result["choices"][0]
        raw = choice["message"]["content"]
        self.last_record.update(
            raw=raw,
            usage=result.get("usage", {}),
            seconds=perf_counter() - start,
            finish_reason=choice.get("finish_reason"),
        )
        if choice.get("finish_reason") == "length":
            raise ValueError("output_truncation")
        return json.loads(raw), self.last_record


def plan_prompt(question, context, catalog):
    system = (
        "You translate a Vietnamese analytics request into a semantic plan, NOT SQL. Return only the requested JSON. "
        "All listed metrics are computable from the approved schema. Supported metric queries use DYNAMIC_QWEN_SQL. "
        "Data availability is checked separately; missing sample rows is not a reason to abstain. "
        "Use ONLY explicitly requested metrics. Available metrics are not requested metrics. "
        "A total/toan he thong has dimensions=[] and grain=null. theo thang/tuan/ngay adds period with month/week/day. "
        "Only theo nha hang adds restaurant_id. Named restaurant scope alone does not add grouping. "
        "No cost/profit columns exist: choose INSUFFICIENT_DATA for profit/cost requests. "
        "An ambiguous restaurant branch without an ID needs CLARIFICATION_REQUIRED. "
        "For either non-SQL mode use metrics=[],dimensions=[],grain=null,sort=null,limit=100. "
        "Otherwise select metrics by meaning, sort=null unless ranking requested, limit=100 unless explicit top N."
    )
    user = json.dumps(
        {
            "question": question,
            "scope_from_trusted_resolver": context,
            "restaurants": [
                {"id": r["restaurant_id"], "name": r["restaurant_name"]} for r in catalog
            ],
            "metric_meanings": {m: d[2] for m, d in METRICS.items()},
            "vocabulary_hints_not_answer": semantic_hints(question),
        },
        ensure_ascii=False,
    )
    return system, user


def sql_prompt(plan, tables):
    domains = {METRICS[m][0] for m in plan.metrics}
    system = (
        "Generate one read-only Snowflake SELECT for this validated plan. Return JSON {sql:string}. "
        "Only physical columns in schema exist. "
        "No invented columns, no markdown. Use the metric definitions verbatim as mathematical definitions, adapting qualified columns if needed. "
        "Use both inclusive date bounds and exact restaurant scope; empty IDs means global. "
        "Project exactly the dimensions and metric aliases. No grouping for scalar totals. "
        "For multiple source domains, aggregate each separately at the SAME dimensions before joining, never join raw orders to reviews. "
        "Order dimensions ascending unless ranking by metric DESC; always LIMIT plan.limit. "
        "Business date: order_date for orders, review_date for reviews."
    )
    if not plan.dimensions:
        system += " This plan requests a SINGLE aggregate row: no GROUP BY, date truncation, dimension columns or ORDER BY."
    elif plan.grain:
        system += " Derive period using DATE_TRUNC(plan.grain,business_date) AS period; period is not a physical column."
    user = json.dumps(
        {
            "plan": plan.model_dump(),
            "schema": {tables[d]: COLUMNS[d] for d in domains},
            "metric_definitions": {m: METRICS[m][1] for m in plan.metrics},
        },
        ensure_ascii=False,
    )
    return system, user


def validate_candidate(proposal, context, catalog, tables):
    """Keep v1 safety and additionally prove exact date/entity filter direction."""
    sql = validate_proposal(proposal, context, catalog, tables)
    tree = sqlglot.parse_one(sql, read="snowflake")
    if set(tree.named_selects) != set([*proposal.plan.dimensions, *proposal.plan.metrics]):
        raise ValueError("exact_projection")
    domains = {METRICS[m][0] for m in proposal.plan.metrics}
    allowed = {tables[d].upper(): d for d in domains}

    def literal(node):
        if isinstance(node, exp.Cast) and node.args["to"].this == exp.DataType.Type.DATE:
            node = node.this
        return str(node.this) if isinstance(node, exp.Literal) else None

    for select in tree.find_all(exp.Select):
        bases = [
            t
            for t in select.find_all(exp.Table)
            if t.find_ancestor(exp.Select) is select and len(t.parts) > 1
        ]
        for table in bases:
            key = ".".join(p.name for p in table.parts).upper()
            if key not in allowed:
                raise ValueError("unrequested_source")
            group = select.args.get("group")
            if not proposal.plan.dimensions and group:
                raise ValueError("scalar_has_grouping")
            if proposal.plan.dimensions and (
                group is None or len(group.expressions) != len(proposal.plan.dimensions)
            ):
                raise ValueError("grouping_dimensions")
            day = "order_date" if allowed[key] == "orders" else "review_date"
            where = select.args.get("where")
            terms = []

            def conjunction(node, terms=terms):
                if isinstance(node, exp.And):
                    conjunction(node.this)
                    conjunction(node.expression)
                else:
                    terms.append(node)

            conjunction(where.this)
            lower = upper = False
            scoped_ids = None
            for term in terms:
                left = term.this
                if isinstance(left, exp.Column) and left.name.lower() == day:
                    if isinstance(term, exp.Between):
                        lower = literal(term.args["low"]) == context["start"]
                        upper = literal(term.args["high"]) == context["end"]
                    if isinstance(term, exp.GTE) and literal(term.expression) == context["start"]:
                        lower = True
                    if isinstance(term, exp.LTE) and literal(term.expression) == context["end"]:
                        upper = True
                if any(c.name.lower() == "restaurant_id" for c in term.find_all(exp.Column)):
                    if not isinstance(left, exp.Column) or left.name.lower() != "restaurant_id":
                        raise ValueError("entity_predicate")
                    ids = (
                        [literal(x) for x in term.expressions]
                        if isinstance(term, exp.In)
                        else [literal(term.expression)]
                        if isinstance(term, exp.EQ)
                        else None
                    )
                    if ids is None or any(x is None for x in ids) or scoped_ids is not None:
                        raise ValueError("entity_predicate")
                    scoped_ids = set(ids)
            if not lower or not upper:
                raise ValueError("exact_date_bounds")
            if (scoped_ids or set()) != set(context["restaurant_ids"]):
                raise ValueError("exact_entity_scope")
    return sql


def propose(client, question, context, catalog, tables, *, corrections=1):
    """At most one correction across both stages, never gold-answer feedback."""
    if corrections not in (0, 1):
        raise ValueError("bounded_correction_budget")
    from src.sales.general_service import question_consistency

    evidence = {"protocol": "two_stage_v2", "attempts": [], "corrections": 0}

    def call(stage, system, user, schema, limit):
        try:
            value, record = client.request(system, user, schema, limit)
            evidence["attempts"].append({"stage": stage, **record})
            return value
        except Exception as error:
            evidence["attempts"].append({"stage": stage, **getattr(client, "last_record", {})})
            error.evidence = evidence
            error.stage = stage
            raise

    system, user = plan_prompt(question, context, catalog)
    while True:
        value = call("plan", system, user, PLAN_SCHEMA, 192)
        try:
            if set(value) != set(PLAN_SCHEMA["required"]):
                raise ValueError("plan_fields")
            plan = SemanticPlan.model_validate(
                {**value, **{k: context[k] for k in ("start", "end", "restaurant_ids")}}
            )
            check_plan(plan, context, catalog)
            if plan.mode != "DYNAMIC_QWEN_SQL" and (
                plan.metrics or plan.dimensions or plan.grain or plan.sort
            ):
                raise ValueError("non_sql_mode_requires_empty_plan")
            if plan.mode == "DYNAMIC_QWEN_SQL":
                question_consistency(question, plan)
            break
        except (ValueError, ValidationError) as error:
            if evidence["corrections"] >= corrections:
                failure = ValueError("semantic_plan:" + str(error).splitlines()[0][:100])
                failure.evidence = evidence
                failure.stage = "semantic_plan"
                raise failure from error
            evidence["corrections"] += 1
            category = str(error)
            if isinstance(error, ValidationError):
                category = str(
                    error.errors()[0].get("ctx", {}).get("error", error.errors()[0]["type"])
                )
            user += "\nCorrect the plan. " + json.dumps(
                {"previous_rejected_plan": value, "validation_category": category[:120]}
            )
            if not value.get("metrics"):
                user += " Empty metrics cannot use DYNAMIC_QWEN_SQL; choose an appropriate abstention mode for an unsupported or ambiguous request."
    if plan.mode != "DYNAMIC_QWEN_SQL":
        return Proposal(plan=plan, sql=""), evidence
    system, user = sql_prompt(plan, tables)
    while True:
        value = call("sql", system, user, SQL_SCHEMA, 384)
        try:
            if set(value) != {"sql"}:
                raise ValueError("sql_fields")
            proposal = Proposal(plan=plan, sql=value["sql"])
            validate_candidate(proposal, context, catalog, tables)
            return proposal, evidence
        except ValueError as error:
            if evidence["corrections"] >= corrections:
                # Preserve the actual failed SQL for independent execution grading;
                # caller must validate before any execution, never auto-accept it.
                evidence["validation_error"] = str(error)[:120]
                return Proposal(plan=plan, sql=str(value.get("sql", ""))), evidence
            evidence["corrections"] += 1
            user += "\nCorrect SQL without changing the plan. " + json.dumps(
                {
                    "previous_rejected_sql": value.get("sql", ""),
                    "validation_category": str(error)[:120],
                }
            )

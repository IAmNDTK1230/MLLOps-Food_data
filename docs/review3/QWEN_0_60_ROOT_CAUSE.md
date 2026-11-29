# Qwen strict 0/60 — captured-output diagnostic, 2026-11-29

Original 0/40 development and 0/60 held-out results are immutable. Their dataset, addendum, raw result, manifest and summary hashes were checked before/after; tests enforce those hashes. MAIN_ROOT is an extraction without .git. Genuine checkout is clean on feature/foody-cicd-integration; no CI/CD work or deployment.

## What the old runner actually measured

100/100 responses are JSON parseable, but only 93/100 pass Proposal/Pydantic plan validation. Original recorded first-error buckets are semantic_validation=93, sql_generation=7; those labels misleadingly place Pydantic semantic-plan errors under generation and do not check intent before SQL validation. Correct semantic plans: 18/40 development and 47/60 held-out (strict list ordering in the original scorer). None reached successful validated SQL execution. Therefore end-to-end SQL is 0/60, while conditional execution/result accuracy at the validated-execution gate has denominator zero and is N/A, not independent proof of zero language competence.

## First failing stage, reclassified from raw outputs

| First failure | Development | Held-out | Examples | Root cause / evidence |
|---|---:|---:|---|---|
| Semantic plan generation |20|5|D01–D05; H52|Unrequested dimensions/grain or empty/invalid metrics; JSON is valid but semantic model is not.|
| Metric selection |0|6|H37–H41|Captured metric set differs from requested business measures.|
| Unsupported/ambiguous detection |2|2|D39,D40,H61,H62|Model selects a SQL mode or wrong abstention mode rather than safe supported response.|
| SQL validation |18|47|D07–D09,D12,D13|Intent is acceptable but SQL is missing or refers to nonexistent physical columns.|
| Total |40|60|||

No recorded first failures in model loading, context construction, JSON parsing, timeout or truncation. SQL compilation/execution/result comparison/answer verification were generally not reached by the strict path, so do not present them as independently tested PASS. Entity/dates/limit/sort were included in plan comparison; no first entity-resolution failures in this captured set. No evidence indicates model weights corruption.

Across the original raw labels: column_allowlist=83, non_select=10, invalid plan=7. A read-only in-memory fixture replay, separately from the original score, found 87 nonexistent period-column errors, 10 empty/non-SELECT bodies, 2 sentiment columns wrongly selected from orders, and 1 malformed/unsafe cross-source query. The last adapter error is not a warehouse execution test. H50/H52 request sentiment from STG_ORDERS; H54 mixes raw sources and unresolved metrics aliases. These are real schema/plan problems, not a reason to remove column/SELECT/join checks. The old validator also permits some extra projections/groupings; v2 strengthens those requirements rather than weakening them.

Physical period does not exist: it must be a derived DATE_TRUNC alias when grouping is requested. The single response-schema task overloaded a small Q4 model with plan+SQL and globally primed period/grouping. Recursive schema/defaults cannot enforce Pydantic's conditional nonempty-metric invariant. Nested json_schema compatibility fixes transport; it does not guarantee semantic SQL correctness.

## Export and scientific boundary

reports/analytics_generalization/strict_diagnostic/failure_cases.csv contains all100 case IDs, exclusive diagnostic first failures, raw reason, root cause and reference to immutable raw evidence. summary.json contains counts/examples/protected hashes. No old result was rescored or overwritten.

After inspecting held-out failures to inform systematic changes, the OLD held-out is DIAGNOSTIC/CONTAMINATED FOR FUTURE INDEPENDENT CLAIMS. Original score remains a valid historical measurement of its frozen protocol. A new independently prepared untouched holdout is required before claiming improved generalization; none was fabricated or evaluated here. CROSS_AI_GENERALIZATION_RESULTS.md was absent, so no unverified claim from that missing report was reused.

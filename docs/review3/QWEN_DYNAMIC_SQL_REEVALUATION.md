# Genuine Qwen reevaluation — bounded development only

No full40/60 rerun. Existing Qwen2.5-3B-Instruct Q4_K_M server, same weights/context2048. No new model process, W&B uploads, training or cloud/data writes. One initial D01 pilot failed by abstaining on a supported scalar; pilot_1.json retains it.

## Versioned executed rounds

| Metric | Initial v2:8 cases | Follow-up:3 cases |
|---|---:|---:|
| IDs |D01,D02,D06,D11,D16,D22,D39,D40|D01,D39,D40|
| Structured semantic-case success |6/8|2/3|
| Plan/mode accuracy |6/8|1/3|
| A: Dynamic SQL result+intent correct, supported denominator |2/6|1/1|
| End-to-end dynamic/policy handling over ALL cases |2/8|1/3|
| Validated SQL execution success, supported denominator |3/6|1/1|
| Conditional result equivalence given executed SQL |2/3|1/1|
| B: Compiler on model plan, supported denominator |6/6|1/1|
| Compiler on independent oracle plan (not language accuracy) |6/6|1/1|
| C: Independently generated SQL accepted against compiler AND oracle |2/6|1/1|
| D: Captured-proposal hybrid policy replay |6/8|1/3|
| Unsupported/ambiguous mode detection |0/2|0/2|
| Timeouts / truncations |0/8,0/8|0/3,0/3|
| P50 / P95 seconds |25.048 /49.451|21.232 /21.910|

Initial genuine SQL successes: D02 monthly revenue and D22 monthly negative-review count. Scalar D01 failed by adding an unwanted time dimension; D11 executed but used the wrong AOV computation/grouping. Final-source follow-up D01 produced correct scalar SQL; cost D39 wrongly selected clarification, D40 failed semantic-plan validation. Do not cherry-pick 1/1 as overall100%: follow-up handles only1/3 requests correctly. Repeated IDs are development debugging, not independent samples.

19 generation calls in initial round,6 in follow-up,1 pilot. Prompt tokens measured <=484(initial),<=551(follow-up); completion tokens <=141/82 respectively, within the actual context budget. JSON syntax is not equivalent to conditional semantic-schema validity. All model outputs and per-call usage/latency/finish_reason are retained.

Answer accuracy: deterministic rendering of executed rows only; independent human/LLM answer quality NOT TESTED. Production hybrid routing/live warehouse acceptance NOT TESTED. Full development and new untouched holdout NOT RUN. No held-out question or expected plan was sent to the model. Original0/60 is unchanged and not compared as an unbiased test improvement after diagnostic exposure.

Artifacts: reports/analytics_generalization/v2_development and v2_followup each contain manifest, append-only results.jsonl, summary and small source snapshots matching sealed SHA256. These are experiment-code artifacts, not project/model copies. Original frozen data/result hashes are independently enforced by tests.

Per-call declared JSON-schema validity was independently checked with jsonschema:19/19 initial and6/6 follow-up. Conditional semantic-plan validity is lower as shown above. Latencies include measured prompt preparation, model calls, correction and fixture validation, not browser/GPU-only latency.

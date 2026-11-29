# Actual Qwen continuation — complete negative result

No restart or rerun of the completed campaign. The interrupted process completed all 40 development + 60 held-out cases. Accepted local Qwen2.5-3B-Instruct Q4_K_M via existing llama.cpp endpoint, context 2048, concurrency 1, temperature 0, seed 42, max_tokens 640, 45-second timeout. No training, downloading or W&B upload.

Frozen original SHA256: 3e2815e7430d6ca27dcdad69534fcb4fc3dd4c4bb30b39a2839a7ed758d360ee. Before ANY held-out inference, disjointness checking identified two exact duplicated policy questions (H59/H60). Original file remains byte-for-byte unchanged. A sealed pre-heldout addendum replaces them with H61/H62; SHA256 d687999f9cb9d3fe1445238ba609ed05f16023a97b2ed0bd99d7c00be1b06a17. All 40+60 effective questions remain preserved. Raw v1/v2 development-only probes and manifests retained. No held-out-driven prompt/router edits after evaluation.

| Split | Dynamic strict SQL | Verified compiler using oracle plan | Captured-proposal hybrid policy replay | P50 / P95 seconds |
|---|---:|---:|---:|---:|
| Development | 0/40 | 38/38 supported | 18/40 | 19.264 / 28.923 |
| Held out | 0/60 | 58/58 supported | 47/60 | 22.421 / 28.827 |

These are different experiments. Compiler/oracle results do not measure language understanding. Hybrid is offline policy replay of captured proposals, not production routing acceptance. Prior deterministic fallback 92/92 is NOT dynamic Qwen accuracy. Neither SQL model improvement nor full generalization is established.

Runner first-failure categories: semantic_validation 93, sql_generation 7. Recorded reasons: column_allowlist 83, non_select 10, unsupported-metric Pydantic errors 7. This is validator/runner taxonomy, not an independent human quality review. Strict plan list ordering can over-penalize equivalent list order; raw outputs are preserved for a separately versioned posthoc grading audit. Do not tune the locked TEST set or rewrite these scores.

Runtime schema probe: legacy response_format.schema returned a schema-violating object; nested response_format.json_schema={name,strict,schema} returned the constrained enum. Gateway now uses the nested form and rejects finish_reason=length for both text/JSON. See official llama.cpp grammars and server README for protocol context: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md . Probe outcome is evidence for this installed runtime, not all server versions.

Evidence: reports/analytics_generalization/{frozen_tasks.json,heldout_addendum.json,evaluation_manifest.json,dynamic_results.jsonl,summary.json}; docs/review3/CROSS_AI_FAILURE_CASES.csv. Frozen source SHA matches the manifest after these changes. General SQL integration remains opt-in (FOODY_GENERAL_SQL_ENABLED=false default), not enabled or deployed in the accepted runtime. No further model invocation required for this task.

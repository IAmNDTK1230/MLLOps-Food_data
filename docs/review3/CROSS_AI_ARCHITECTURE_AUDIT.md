# Cross AI architecture audit — 2026-11-29

MAIN_ROOT is authoritative extraction; genuine feature checkout remains clean at db961723a24b0afc8af24ddae2a1fb02c8bf206e. No commit/push/deployment.

## Actual paths
|Entry / predicate|Implementation|Execution class|
|---|---|---|
|POST /sales-ai, dimensional revenue/ranking/mixed questions|service.answer_question → dimensional.matches/answer → route_cross → cross_sql.answer_sql|QWEN_GENERATED_SQL if accepted; VERIFIED_ANALYTICS_FALLBACK otherwise|
|Other Sales questions|order_questions.answer, compound.sales_answer, verified_simple.answer, sales_answer → text_to_sql.answer_with_text_to_sql|Mixture of parameterized templates, generated PostgreSQL mart SQL and deterministic fallback|
|POST /cross-analysis|cross_chat.analyze_chat → cross_hybrid.dispatch → route_cross|Dimensional SQL, explicit legacy compound templates, or grounded legacy/RAG|
|Quantitative monthly Cross|cross_sql.reference_query / _answer_sql|Independent domain aggregates then restaurant+month join; no unnecessary RAG sample lookup|
|Qualitative reviews|cross_hybrid.review_answer → accepted RAG V3|Retrieval/citation support checks, not aggregate frequency evidence|
|UI snapshots/history|sales_view cache_data/session_state; cross_chat_view scope reset|Cached snapshots/display state, not all SQL is cached|

cross_sql analytical_connection selects configured FOODY_CROSS_ANALYTICS_BACKEND. Snowflake uses restricted FOODY_AI_READER (or configured role), verified CURRENT_ROLE, secondaryrolesNONE, statementtimeout5s; database configurable/identifier-validated, STAGING.STG_ORDERS/STG_REVIEWS. PostgreSQL requires FOODY_AI_DATABASE_URL, foody_ai_readonly role and READ ONLY transaction. No new direct cloud writer.

Generated SQL must pass AST table/column/function/read-only checks, business date/entity/metric/grain/projection checks and actual result comparison with reference SQL. Fallback is executable deterministic reference SELECT, not a label guaranteeing universal semantic truth. Fixed compound SQL and parameterized marts remain separate paths, clearly labelled.

New dimensional path runs before broad single-order/restaurant-total fallback. Legacy causal/multi-aspect conversations retained. Source/cache/request path recorded via separate redacted trace, not guessed from one badge. No model downloads/retraining or business database migrations.

# Golden evaluation protocol

scripts/review3/analytics_golden.py defines46controlled Vietnamese questions:month topN,AZspecificscope,store/branchranking,highestpositive/negative month,AZmonthly,monthlypositive/neutralCross,paraphrases;6extra date windows includeempty/year2024,futureDecember and samequestion/differentfilters. Known fixture cases include pending order excluded from delivered revenue,multipleorders+reviews perkey,invalid sentiment,review-only restaurantmonth/sales-only keys and deterministic ties. IDs unique; repeat reviews are distinct IDs, not deduplication of historical data.

LayerA independent oracle aggregates Python tuples, never calls productionplanner/referenceSQL. Eachcase declares expectedmetric/dimension/IDs/limit/dates; JSON contains expectedrows/schema and actualrows. Runner executes real service.answer_question and cross_chat.analyze_chat with disposable SQLite data, SQL dialect translation only for localfixture execution, forced model rejection and network-free fakegateway. Actual production SQL validator/executor/reference/fallback/renders run. No accepted files/PG/Snowflake written.

Independent hand-authored modeldraft test exercises QWEN_TEXT_TO_SQL acceptance vsPythonoracle; separate polarity/grain/destructiveSQL tests rejectwrongdrafts. It is protocol testing, not actual Qwen generationaccuracy. No test-set tuning/retraining.

Additional regression cases cover ambiguity,unknown/unsafe input,authorization,trace privacy,emptyresult,contrast,normalUI invitation removal,existingRAGcitations and semantic badges. These unit tests are not all included in the46question metric denominator; broad OOD/human language quality and true duplicate-source ingestion coverage remain limited.

LayerB:Q01–Q08 actual restricted SnowflakeSTAGING readonly SELECT results compared with independently authored SQL (IFF/COUNT_IF/correlatedaggregates), not production reference_query reused as gold. No Qwen/cloud writes. RAW metadata not visible to reader. Sameconnection/currentdata,not a formally frozenTimeTravel snapshot; record window2025-01-01…2026-11-29. Owner must establish approved frozen snapshot and RAWread access before publishing reproducible warehouse/model accuracy.

Reproduce fixtures: .venv-ci/Scripts/python.exe -B -m scripts.review3.evaluate_analytics . Writes fixture-only JSON/CSV under docs/review3;no model/network. Do not call a future live runner without read-only role/source approval.

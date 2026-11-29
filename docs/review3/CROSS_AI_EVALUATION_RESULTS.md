# Actual analytics evaluation

## LayerA fixture-only
46questions ×2actualentrypoints=92executions. Intentaccuracy1.0;SQLresultaccuracy1.0;semanticmismatch0;sentimentcaseaccuracy1.0;topNaccuracy1.0;answernumericcoverage1.0. Fallbackrate1.0 is intentional forced model rejection, not production fallback frequency. Numericcoverage is not independently scored natural-language quality.

Latest measured localfixtureP50=23.1316ms,P95=41.1276ms; priorrunP50=28.68755/P95=43.8249. Different executions, not before/afteroptimization evidence. NoSnowflake/Qwenmodeltime included. Machine-readable CROSS_AI_EVALUATION_RESULTS.json/.csv stores everyexpectedplan/rows/actualrows/requestID/timing. qwen_model_accuracy and live_warehouse_accuracy intentionallynull.

## LayerB real read-only Snowflake
CROSS_AI_WAREHOUSE_RESULTS.json has Q01–Q08 currentdata equivalencePASS (not model/UI acceptance).
|Case|Rows|Seconds for new SELECT + independentreference pair|
|---|---|---|
|Q01|5|1.1881|
|Q02|5|0.5682|
|Q03|5|0.6229|
|Q04|1|4.1891|
|Q05|1|1.1522|
|Q06|22|0.5177|
|Q07|23|1.0455|
|Q08|5|0.9415|

Window2025-01-01…2026-11-29,systemscope exceptexplicitAZ1803. Q04April2026/1100positive/2717705703VND;Q05May2026/93negative/2868434368VND. These are currentread-only aggregate results; selected UI context can narrow scope, trace must show it. Q08“highrate”threshold unresolved: candidate ranking only, not full business semanticPASS.

No actual Qwen inference requested. SQL source was loaded only into short-lived childPython process for read-only verification; no running container source/image/mount overwritten. No production orders/reviews/cloudwrites. Rawtable visibility/frozen-snapshot/livebrowserfixedsource acceptance remainBLOCKED/NOTTESTED. Overall PARTIAL.

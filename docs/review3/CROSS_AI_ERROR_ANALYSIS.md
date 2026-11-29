# Error taxonomy and evidence

|Code|Meaning|Handling/evidence|
|---|---|---|
|E01|INTENT_PARSING|blank/invalid/unsupported grammar; genericValueError fallbackclassification|
|E02|ENTITY_RESOLUTION|unknown IDs/ambiguousbranches; no silent choice|
|E03|SQL_GENERATION|explicit failed_stage=sql_generation,including controlled rejected-model fixtures;legacy coverage may vary|
|E04|SEMANTIC_VALIDATION|grain/projection/polarity/scope/reference mismatch, model rejection may be coarse|
|E05|DATA_OR_QUERY_FILTER|no matching reference rows informational or unavailable source; distinguish finalstatus|
|E06|FALLBACK_ROUTING|fallback-related explicit failures; actual SQL path retained|
|E07|SENTIMENT_MAPPING|sentiment validation,may accompanyE04|
|E08|RAG_RETRIEVAL|retrieval failures where emitted; preserve evidence absence|
|E09|ANSWER_GENERATION|unclassified execution/render exception; no raw error text|
|E10|CACHE_OR_SESSION_STATE|cache/session-specific errors where detected; not inferred just from same answer|

Multiplecodes permitted. New SQL attempts retain explicit failed_stage(sql_generation,sql_validation,sql_execution,semantic_validation), mapped toE03/E04/E05. classify() remains conservative for legacy exceptions; not all historical stages can be classified perfectly. Model rejection reasons redacted/allowlisted; missing observations remainunknown. No blanketclaim all10types observed.

Confirmed source E01/E04/E06/E07 causes:missedmonth/store grammar;followup“thangdo”prefixcollision;forcednegative/restaurantCross;compoundpreemption;emptyarrays without projectioncontract. Corrected in router/SQL/adapter. Source tests and92fixtureexecutions verify corrections.

Originalzero-rowQwen case not regenerated live: exact model draft/parameters/request trace unavailable, so root cause for that specific empty execution remainsUNCONFIRMED. Current zero-row result accepted only if matching reference and validated plan; returnedNO_MATCHING_REFERENCE_ROWS/E05informational, no filter broadening. No retrospective fake request traces.

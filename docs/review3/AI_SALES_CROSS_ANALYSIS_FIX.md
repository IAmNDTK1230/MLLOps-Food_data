# Sales/Cross repair

## Changed logic
cross_router:recognizes month/store synonyms, limits, sentimentPOSITIVE/NEGATIVE/NEUTRAL, explicit/system/selectedcontext and entity ambiguity. Follow-up regex uses word boundaries. as_dict exposes intent,metric,scope,grain,dates,topN,sort,ambiguity,rule-based confidence (not probability). Explicit periods intersect active date bounds; disjoint scopes raise clarification, not broadening. Cross UI displays active filters.

dimensional.py + service.answer_question intercept supported dimensional questions before broad total fallback. cross_hybrid dispatch prioritizes dimension/polarity over legacy compound. Genuine aggregate+monthly-average/reconciled breakdown behavior preserved.

cross_sql.reference_query:
- Revenue:SUM CASE UPPER(status)=DELIVERED THEN COALESCE(total_amount,sales_amount); businessorder_date, never ingestion date.
- Month ranking DATE_TRUNC(month,…), descending metric, deterministic period tie, requestedN.
- Restaurant ranking restaurant_id/name/revenue, deterministicID.
- Reviews:verified is_valid_sentiment boolean and uppercasepolarity, not customerstars.
- Cross:aggregateSales andReviews independently at restaurant+month;FULL JOIN on compatible keys then rollup to requested systemmonth. Missing-domain values remainNULL, not fabricatedzero.
- Highestsentimentmonth selected by that sentimentcount; same-month revenue returned.
- Pure numeric Cross does not load RAG to fetch decorative sample quotes.

verify_scope checks businessdate/entity bounds, monthlyAST, returnedaliases and polarity before model query execution, including emptyresults. Generated rows compared to reference rows. Details separately expose read-onlyvalidation/execution/semantic-reference comparison/answer rendering. UI removes unconditional plainVerified badge/title; unknownsemanticstatus=NOT_REPORTED. No cache-only success.

## Limits
Q08“tỷ lệ cao” has no numerical threshold. UI now explicitly calls rows revenue-ranked candidates with negative rate for comparison/ties; does NOT claim all pass a high-rate cutoff. Exact threshold filtering needs clarified business rule.
Local marts and Snowflake sources have separate freshness; no silent overwrite. Restricted Snowflake RAW columns not visible; STAGING comparison authorized. No real Qwen quality rerun or frozen snapshot. No causal claims from aggregates or one review.

## Files
app/api.py,app/ordering.py;src/sales/{cross_router,cross_sql,cross_hybrid,cross_chat,service,semantic_plan,question_scope,vietnamese,dimensional,trace}.py;src/monitoring/ai_timing.py;src/ui/{ordering_styles,analytics_debug,sales_view,cross_chat_view}.py;tests/conftest.py,test_analytics_semantic_repair.py;scripts/review3/{analytics_golden,evaluate_analytics}.py.
No changes to genuine checkout,privateenv,models,indexes,volumes,cloud datasets or accepted ZIP.

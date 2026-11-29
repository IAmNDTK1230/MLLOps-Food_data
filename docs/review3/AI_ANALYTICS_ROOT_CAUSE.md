# Analytics root causes

## Reproduction scope
Source router reproduced Q01–Q08 with selected_id1803,2025-01-01…2026-11-29 and controlled catalog. Original numeric symptoms (AZ318791037,negative55,zero rows,62.4s) were user reports, not independently replayed by invoking live Qwen. Before source plans:
|Input|Before metric/dimension/limit|
|---|---|
|Q01 top5months|delivered_revenue/scalar/5|
|Q02 5monthsAZTea|delivered_revenue/scalar/1|
|Q03 top5stores|delivered_revenue/scalar/5,selected1803 retained|
|Q04 highest positive month + revenue|sales_negative_reviews/restaurant/5|
|Q05 highest negative month + revenue|sales_negative_reviews/restaurant/5|
|Q06 monthlyAZTea|delivered_revenue/scalar/1|
|Q07 monthlypositiveCross|sales_negative_reviews/restaurant/5|
|Q08 revenue+negative rate|sales_negative_reviews/restaurant/5|

## Confirmed causes / corrections
1. cross_router recognized only “tháng nào/theo tháng”, omitted topNmonths/5months/từngtháng; store synonyms absent. Now explicit dimensions/limits.
2. Cross branch unconditionally replaced metric with sales_negative_reviews and dimensionrestaurant. Now preserves polarity/month.
3. Follow-up regex “thang do” matched prefix of “thang doanh thu”; fixed word boundaries. “top3nhàhàng” also collided with three-demo-restaurant scope; ranking now excluded.
4. order_questions and compound routes could answer a broad aggregate before dimensional route. New priority adapter/dispatch retains contract; does not repurpose restaurant total as monthly fallback.
5. SQL result equality alone with empty arrays cannot verify grain/polarity. New projection/month/label AST checks occur before execution.
6. Monthly time-series detection initially changed monthly-average/aggregate+breakdown semantics; regression exposed4failures, corrected exclusions rather than changing expected accepted totals.
7. Warning CSS generic nested text/background rules allowed incompatible layers. Explicit light/dark warning palette and scoped descendants.
8. Checkout invitation field was not decorative: sent X-Foody-Demo-Code. Removed only normal checkout input; separate activation verifies backend credential non-mutating, checkout rechecks it.

## Current read-only warehouse evidence
CROSS_AI_WAREHOUSE_RESULTS.json:Q01–Q08 all match independently authored Snowflake STAGING reference SQL, no Qwen calls. Global scope unless namedAZTea;2025-01-01…2026-11-29. Q01top5month rows;Q02top5AZmonths;Q03top5restaurants;Q06AZmonthly22rows;Q07monthly23rows.
Q04 selects2026-04,positive1100,revenue2717705703VND. Q05 selects2026-05,negative93,revenue2868434368VND.
This verifies current SELECT logic, not deployed UI/model accuracy or frozen-snapshot production certification.

## Date/performance findings
Read-only Snowflake found5081future-business-date orders,sourcehistorical,source_dataset literal backslash-N,2026-11-30…2026-12-31. Provenance incomplete; no proof timezone error or specific generator. Do not rewrite/delete. Separate business/ingestion/update dates and flag future maxdate; active windows remain bounded.
Local content-free telemetry today:CrossSQL16calls14.052–43.215s;SalesSQL1record61.709s;2Salesgeneration calls22.385/22.700s. No common request trace proves exact original62.4s decomposition. Model retries/timeouts are a confirmed latency risk; new Cross SQL uses20s per generation attempt, skips repeated transport failure; no before/after speedup claimed.

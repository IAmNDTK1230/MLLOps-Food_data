# Relevance label mapping — source verified, weak supervision only

Artifact: models/phobert_absa/relevance.joblib, SHA256 924dff55776c160ecb6f13f155ea731cbe28069a5731aa93cfcc6648545f3a77. It is identical to the original exported ZIP artifact.

| Class index/value | Actual training meaning | Evidence |
|---|---|---|
| 0 | news_proxy | Executed notebook cell 6: news_splits[s].assign(label=0); classification_report target_names[0]=news_proxy. |
| 1 | restaurant_proxy | Executed notebook cell 6: Restaurant text DataFrame label=1; target_names[1]=restaurant_proxy; probability uses classes_.index(1). |

Source: `<LOCAL_PATH>`, cells 0, 4, 6, 12 and 14. Notebook hash 0f033601ad8641f63cf168ce1b03d633b6bd3d8e165052b57ad6f0c7e2b59462. Current saved classes, char TF-IDF 3–5 grams / 150000 features and balanced LogisticRegression seed42 match the source. Proxy dev supports 169/1252 and test supports 169/500 match exported metrics.

Mapping status: **VERIFIED_SOURCE_PROXY_LABELS**. This resolves numeric class meanings; it does NOT prove manually annotated real-world relevance or spam performance. Do NOT relabel every news_proxy sample as true NOT_RELEVANT ground truth.

Recipe: VLSP 2018 Restaurant (commit 4f75c638f1885ccf899b5515adef89da54a119a4) plus vanhai123/vietnamese-news-dataset revision b3169868ffe23537827ec9ae2d8f6f38db437c8d, news_dataset.csv/content. Unicode/space normalization, underscores replaced, 120-word maximum for proxy only.

Original decision policy: P(class1)<=0.2 out_of_scope; P(class1)>=0.8 analyzed; intermediate needs_review. Thresholds are uncalibrated initial settings, not human-gold validated or tuned to the political example. A score around 0.30 is in the original uncertainty region, not evidence of neutral restaurant sentiment.

Production fallback policy in the prepared patch: keep this weak proxy disabled as a decision-maker until acceptance; use an explicitly named versioned domain-rule gate, never present its decisions as calibrated model probabilities. Short comments are not rejected merely for length. Ambiguity/false positives/negatives require independent human relevance evaluation. No production deployment or backfill was executed during the current audit-first step.


## Accepted product routing policy (current continuation)
The numeric source mapping remains 0=news_proxy, 1=restaurant_proxy. The product now executes this saved weakly-supervised proxy before loading ABSA. P(restaurant_proxy)>=0.8 routes RELEVANT; <=0.2 routes NOT_RELEVANT except a documented very-short dining-domain safeguard. In the open interval (0.2,0.8), a versioned lightweight domain phrase gate routes RELEVANT when dining evidence exists and NOT_RELEVANT otherwise. Very short domain-bearing comments (up to three tokens) retain RELEVANT even when the source-proxy score would reject them, because that training source does not establish short-comment validity. This guardrail is explicit and confidence is not fabricated.

The decision metadata preserves UNCERTAIN or SHORT_DOMAIN_GUARDRAIL and the raw uncalibrated proxy score; UI explains heuristic routing for uncertain rejected input. A NOT_RELEVANT result never becomes NEUTRAL and never loads PhoBERT. RELEVANT with no detected aspects remains NEUTRAL with NO_ASPECT_DETECTED. No human relevance F1 is claimed. Four actual examples and the UI smoke evidence are saved under experiments/vlsp2018_absa/reports/.

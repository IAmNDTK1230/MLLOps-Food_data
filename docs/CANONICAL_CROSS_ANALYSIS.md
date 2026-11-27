> Latest acceptance: `reports/cross_chat/v4_acceptance_report.json` — 8/8 generated, 0 fallbacks, 2 rejected drafts corrected on retry, 226 focused tests passed. Earlier acceptance sections below are historical.

# Canonical paired import and Cross Analysis

The running `foody-full-demo` PostgreSQL database remains the canonical source.
No separate Cross Analysis database, raw-data silo, model training run, project
copy, Docker project or portable ZIP was created for this change.

## Import identity and audit

The supplied pair was found as `sale (1).csv` and `review (2).csv` in the user's
Downloads directory. Both contain 5,400 unique order IDs, with exact pairwise
restaurant agreement. The source file hashes are recorded in
`reports/paired_import/applied_import.json`.

Migration 010 adds provenance fields to the existing canonical facts. The marker
is `paired_3restaurant_2025_2026`; `source_order_id` retains the original ID.
The 5,187 noncolliding orders retain their original canonical order ID. For the
213 collisions with unrelated existing orders, the new ID is:

```
PAIR- + sha256(source_dataset + ':' + source_order_id + ':' + restaurant_id
              + ':' + ISO_order_date)[:40]
```

Both members of a Sales–Review pair use that same canonical ID. Historical
orders keep their original keys and business fields. Review identity is
`paired_` plus SHA256 of dataset and original order ID. Conflicting business
fields or ambiguous existing reviews abort import rather than overwrite data.
Raw comments, ratings, addresses and source review dates remain unchanged.

`reports/paired_import/collision_mapping.csv` documents all 213 transformations,
including restaurant/date and fingerprints of the original historical orders.
`final_verification.json` verifies all 5,400 pairs and original raw fields.
`second_import.json` records zero new Sales and zero new Reviews on reimport.

Canonical totals changed from 400,009 orders / 15,462 reviews to 405,409 orders /
20,862 reviews. All 5,400 new pairs are linked; none of the 213 pairs were skipped.

## Production inference and shared retrieval

Only pending imported reviews are enriched with the existing production
relevance gate and PhoBERT checkpoint. No fitting, retraining or checkpoint
modification occurs. 5,069 relevant reviews received all 12 native predictions;
331 NOT_RELEVANT reviews bypassed PhoBERT and retrieval. Native mentioned aspects
and current model version drive analytics. Sentiment labels are predictions,
not human ground truth. Relevance uses the existing weak/proxy classifier and
guardrails, not a new human-labeled relevance benchmark.

Raw rating stays unchanged. Analytical views normalize live ratings from /5 to
/10; historical ratings already use /10. NOT_RELEVANT rows remain in canonical
raw data but do not enter ABSA sentiment or aspect denominators.

Existing Chroma, BM25 and review registry paths are reused. Both indexes grew
from 15,456 to 20,525 documents, adding exactly 5,069 eligible imported reviews.
A bind-mounted SQLite I/O interruption was resumed without rebuilding historical
indexes: vector completion runs in the existing backend, while BM25 completion
uses native Windows SQLite against the same index. `PRAGMA quick_check` passed.
The second sync inserted zero documents and left the registry unchanged.

The preexisting corpus has two historical corrupted-text exclusions and four
older live reviews absent from the indexes. These preexisting gaps were not
silently represented as newly synchronized data. Every eligible imported ID and
raw text was checked in both shared indexes.

## Analytical and generation flow

`cross_plan.py` resolves canonical restaurant entities, explicit dates, months,
quarters, comparisons, trends and aspects into a bounded typed plan. Explicit
question scope overrides BI selectors; follow-ups inherit structured scope.
Ambiguous month/year input requests clarification. Queries span at most three
years and daily grouping at most 93 days.

`cross_repository.py` aggregates current canonical Orders, Reviews and current
version native aspects. Revenue uses Delivered orders. Cancelled/Refunded counts
and exact order-to-review status links remain distinct. There is no imported-only
filter. Observations with zero aspect mentions have no defined aspect rate.
Complaint-period selection excludes months with zero relevant negative mentions.
Pearson requires at least three paired periods and nonconstant series; it is
descriptive and does not establish causality.

The typed evidence packet contains the plan, restaurant names, sales/review/
aspect/trend/comparison metrics, numbered facts, bounded retrieved reviews,
limitations and source IDs. BM25 candidates are fetched again from PostgreSQL
and checked against restaurant, period and model-version constraints. A bounded
SQL evidence fallback supplies actual canonical reviews when retrieval has no
aligned hits. Quotes are raw text excerpts, not synthesized customer statements.

`cross_chat.py` sends a context-budgeted subset to the existing Qwen gateway.
Qwen generates Vietnamese prose and selects fact/review reference IDs. Citation
formatting may render those model-selected IDs when inline markers are absent;
it never invents evidence IDs. Strict validation checks IDs, numeric values,
units, date scope, entity scope, exact quotes and causal wording. One retry is
allowed; failure produces a visibly identified grounded fallback. This is a
conservative guard, not a formal proof of arbitrary natural-language meaning.

## UI, observability and operations

POST `/cross-analysis` is the backend entry point. Cross Analysis chat appears
inside the single BI page after Reviews and before Ask AI. Ask AI remains the
Sales Text-to-SQL workflow, and Review RAG remains separately available. Chat
stores bounded messages and structured follow-up scope. Evidence and mode are
available in a collapsed expander.

Backend Prometheus metrics count requests, generated answers, fallbacks,
validation failures and duration. The provisioned `foody-review2` Grafana
dashboard includes requests, generated answers, fallback rate and P95 latency.
Live acceptance JSON, service checks and test logs are under `reports/cross_chat`
and `logs/canonical_cross_focused_tests.log`.

The source files are edited in place, with runtime copies deployed into the
existing containers. A future container image rebuild must use this current
source and the same compose project, volumes and relative asset paths. The
previous portable ZIP and PostgreSQL dump were not regenerated by this task;
they do not contain this newly imported database state.

## Final acceptance evidence

`reports/cross_chat/final_report.json` covers all 23 requested reporting items.
The final eight cases produced two accepted Qwen answers and six visible grounded
fallbacks. This remains a generation-quality limitation, not a claim that all
five sample questions received fluent generated answers. The accepted cases are
the Food Quality comparison and the initial three-restaurant quarterly comparison.
All three conversation turns retained the correct restaurant/date scope.

An independent raw-row audit verified all 59 packet facts and 34 scoped review
references (including repeated references across cases). It recomputed values in
Python and Pearson with the standard library, independently of the repository
aggregation functions. The final focused suite passed 138 tests with four existing
scikit-learn artifact-version warnings. A separate forced two-attempt rejection
produced the expected grounded fallback against actual canonical data.

After the final backend restart, live Prometheus counters showed three requests,
one generated answer, two fallbacks and four rejected attempts. Counter resets on
restart explain why these process totals differ from the eight saved acceptance
cases. PostgreSQL and all seven HTTP services passed readiness checks.

## Semantic claim contracts (v4)

`config/cross_analysis_validation.json` defines near-zero Pearson magnitude as
`abs(r) <= 0.1`. This descriptive tolerance does not permit exact-zero claims
when the coefficient is nonzero. Vietnamese near-zero paraphrases are accepted
only with verified correlation evidence. Approximate equality uses the larger
of absolute tolerance 0.000001 and 1% of the larger absolute operand. Exact
numeric/money grounding remains unchanged.

The backend derives consecutive-month same/opposite movement counts and
first-to-last endpoint directions separately. It supplies explicit comparison
contracts and Food Quality positive/neutral/negative rates with mention counts.
WHY packets choose the earliest lowest-revenue month on a tie and carry orders,
ratings, sentiment, cancellations/refunds, native aspects and retrieved reviews;
`cause_available=false` prevents attributing causes. Temporal contrasts need
explicit previous-period values or verified changes. Required Sales/Review
domains are validated independently of phrasing. One precise corrective retry
is allowed; failed grounding retains a visible deterministic fallback.

All enrichments are read-only packet transformations. Canonical tables, the
213 collision mappings, trained models, BM25 and Chroma are not changed.
The older acceptance sections above are historical; the v4 acceptance report
records the latest run, including raw drafts and actual telemetry.

# DATASET AUDIT

Campaign defense_20261124_v1; read-only. No dataset substitution or random re-split.

VLSP Restaurant: 4751 human-annotated rows; TRAIN/DEV/TEST=2961/1290/500. Raw SHA256 774ad3abe6332469829947dff668bbf7f051d88a2514cc678e995307fe4ceb29.

Exact cross-split unique-text overlap: {'train__dev': 38, 'train__test': 0, 'dev__test': 0}. Clean DEV selection rows=1252. Original memberships preserved; full test remains 500 rows.

Near-duplicate audit: {'dev': {'nearest_train_cosine_ge_095': 41, 'threshold': 0.95, 'method': 'train-fit char-trigram TF-IDF, nearest TRAIN neighbor; audit only'}, 'test': {'nearest_train_cosine_ge_095': 0, 'threshold': 0.95, 'method': 'train-fit char-trigram TF-IDF, nearest TRAIN neighbor; audit only'}}. These potential leaks are not silently removed or used to tune on test; separate text-only sensitivity masks are saved.

| Split | Rows | Duplicate rows | Mean words | P95 words |
|---|---:|---:|---:|---:|
| train | 2961 | 2 | 56.16 | 132.0 |
| dev | 1290 | 0 | 52.22 | 126.0 |
| test | 500 | 0 | 173.34 | 314.04999999999995 |

## Label spaces and provenance

VLSP 12 x 4 human labels are never combined with VN-MSA-Sar 3-way aspect-conditioned sentiment, Foody model-generated labels, or the weak relevance proxy. Exact per-aspect distributions, nulls and membership hashes are in campaign_dataset_audit.json. VLSP mirror revision 63f952ad797c48ca27058ca0da009b9e453727b2 was previously verified against ds4v commit 4f75c638f1885ccf899b5515adef89da54a119a4; the raw source hash is rechecked by the loader.

VN-MSA-Sar historical numbers are retained as historical only; its original saved canonical data/splits are absent in the current extraction. No replacement dataset or made-up split is used. Relevance source rows/splits and independent human relevance gold are missing: no new supervised relevance accuracy claim.

Foody review sentiment/aspect/relevance outputs are predictions. The six old retrieval queries contain incomplete known positives and cannot establish full-corpus recall. The frozen 50 Sales/Cross questions are historical regression assets, not an independent fine-tuning test.

## Accepted embedding token limit

Runtime tokenizer probe=128; long probe encoded length=128. Artifact tokenizer config max_length=128 versus model_max_length=512; the pinned loader uses the stricter valid value. 3080/20490 documents exceed the effective input limit; discarded token count=236623. One review remains one production document. The experiment must report truncation for 256/512 windows rather than claiming full embedding. No production index/model is changed.

## Operational canonical snapshots

{
  "orders_canonical.csv": {
    "rows": 405409,
    "columns": [
      "order_id",
      "restaurant_id",
      "date_key",
      "sales_amount",
      "order_status",
      "created_at",
      "updated_at",
      "delivered_at",
      "cancelled_at",
      "total_amount",
      "source",
      "source_dataset",
      "source_order_id",
      "source_row_sha256",
      "restaurant_name",
      "canonical_order_id",
      "order_date"
    ],
    "null_counts": {
      "created_at": 405400,
      "updated_at": 405400,
      "delivered_at": 405403,
      "cancelled_at": 405406,
      "source_dataset": 400009,
      "source_order_id": 400009,
      "source_row_sha256": 400009,
      "restaurant_name": 3603
    },
    "sha256": "c47a017fca02a81ce84606d9a5dcc03941060bbcfea30d51f2c7694cf2ce82d0",
    "label_source": "canonical historical/live operational fields; review predictions are not independent human labels",
    "source_export_timestamp": "2026-11-22T13:15:15.723413+00:00",
    "snapshot_not_current_live_database": true
  },
  "reviews_canonical.csv": {
    "rows": 20862,
    "columns": [
      "review_id",
      "restaurant_id",
      "date_key",
      "rating",
      "predicted_sentiment",
      "sentiment_confidence",
      "predicted_aspects",
      "review_text",
      "order_id",
      "created_at",
      "source",
      "overall_sentiment",
      "overall_sentiment_reason",
      "absa_model_version",
      "relevance_label",
      "relevance_score",
      "relevance_model",
      "relevance_model_version",
      "relevance_reason",
      "aspect_status",
      "source_dataset",
      "source_order_id",
      "source_row_sha256",
      "review_address",
      "source_review_time",
      "review_timestamp",
      "absa_predictions",
      "restaurant_name",
      "canonical_order_id",
      "review_date",
      "comment"
    ],
    "null_counts": {
      "sentiment_confidence": 5406,
      "overall_sentiment_reason": 19971,
      "relevance_label": 15462,
      "relevance_score": 15462,
      "relevance_model": 15462,
      "relevance_model_version": 15462,
      "relevance_reason": 15462,
      "aspect_status": 15462,
      "source_dataset": 15462,
      "source_order_id": 15462,
      "source_row_sha256": 15462,
      "review_address": 15462,
      "source_review_time": 15462,
      "review_timestamp": 15462,
      "absa_predictions": 15462,
      "created_at": 20856,
      "predicted_sentiment": 331,
      "absa_model_version": 331,
      "order_id": 15456,
      "canonical_order_id": 15456
    },
    "sha256": "ef5d189575f31a3f82a34c2d0e39e07ea03e660fb0ea372bc288c955d8ce17b0",
    "label_source": "canonical historical/live operational fields; review predictions are not independent human labels",
    "source_export_timestamp": "2026-11-22T13:15:15.723413+00:00",
    "snapshot_not_current_live_database": true
  }
}

The CSV exports are historical locked snapshots with their original excluded post-acceptance pair and missing timestamps preserved. Docker was unavailable at discovery, so this is not a fresh live PostgreSQL count. The portable sanitized seed remains protected, not restored/re-exported.

Source content is private/local for the authorized research campaign. W&B receives only scalar metrics, safe configs and non-identifying figures; no raw reviews, datasets, keys or checkpoint binaries.

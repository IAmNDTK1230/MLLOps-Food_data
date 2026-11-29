# Installation and restoration guide

## Source checks (no private data/models/cloud)

Python3.12. From source root: create `.venv`; install `requirements-ci.txt`; run Ruff/compilation and `python -m scripts.ci.run_tests` as in README. Existing safety plugin blocks network/model loading in ordinary CI. Source/evidence ZIP are NOT an offline full demo.

## Full AI demo prerequisites

Obtain the exact external files in MODEL_MANIFEST.json and DATASET_MANIFEST.json only through owner-authorized access. Verify SHA256 with `Get-FileHash -Algorithm SHA256 <file>`. Preserve manifest-relative paths. Do not download alternative checkpoints or reconstruct dataset splits. Model binaries, raw customer data, DB dumps and indexes are deliberately excluded from Git/source/evidence packages. Only internal teammate distribution is confirmed for the exact fine-tuned artifacts; no blanket public rights.

Use the existing accepted sanitized portable package separately if supplied by the owner. Follow its own README_START_HERE and checksum. Do not mistake current private working data for the privacy-sanitized portable snapshot. No new large artifact package is created here.

## Environment

Templates only are bundled. Create private .env.local; never upload it. Local mode needs no AWS/Snowflake/W&B credentials. Public checkout requires distinct invitation/operator credentials and per-order tracking key; do not print or put tokens in URL. Cloud mode requires configured restricted roles/write gates and specific owner approval. Source new-machine bootstrap needs approved runtime assets first.

## Accepted machine

Do not run setup/reset/migrations/reseed on the accepted DB during submission. Existing project is foody-full-demo; ports8502 Ordering and8501 Intelligence. Read-only Compose `config --quiet` is safe with the existing four overlays and local env. New source requires a separately reviewed build/deployment; this task does not activate it. Airflow remains paused; no blanket start/unpause for recovery.

## Reviewer actions

Inspect README/status/known limitations; inspect evidence and manifests; run model-free tests. Request private artifacts separately. Only after appropriate owner approval may a separate clean-machine full AI/cloud acceptance be attempted.

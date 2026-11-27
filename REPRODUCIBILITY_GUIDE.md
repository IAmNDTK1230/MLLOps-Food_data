# Foody Intelligence — Reproducibility guide

Date: 2026-11-25. Source quality, scientific reproducibility and production acceptance are separate.

## Development / model-free checks

Use Python 3.12, not the machine's default Python 3.9. The existing .venv-ci is local and ignored. On a clean development checkout:

```powershell
py -3.12 -m venv .venv-ci
.\.venv-ci\Scripts\python.exe -m pip install -r requirements-ci.txt -r requirements-ci-dbt.txt
.\.venv-ci\Scripts\python.exe -m pip check
.\.venv-ci\Scripts\python.exe -m ruff check src app dags scripts tests experiments/scripts
.\.venv-ci\Scripts\python.exe -m scripts.ci.compile_configs
.\.venv-ci\Scripts\python.exe -m scripts.ci.run_tests
.\.venv-ci\Scripts\python.exe -m scripts.ci.parse_dbt
.\.venv-ci\Scripts\python.exe -m scripts.ci.parse_dbt --action compile --project dbt_foody/foody_analytics
.\.venv-ci\Scripts\python.exe -m scripts.ci.dbt_contracts
```

CI dependencies are bounded CPU libraries, including UI imports needed for synthetic Sales presentation tests. They contain no model weights or training dataset. Tests use synthetic rows and mocked services; private assets are unavailable to the tests. The pre-commit configuration uses system hooks, so activate the Python 3.12 environment and install pre-commit separately before installing hooks in a genuine checkout. Hook installation was not performed in this extraction.

## Provenance and historical research

experiments/configs, dataset/model manifests, evaluation scripts and sanitized figures retain run IDs and hashes. Accepted served weights live under models/; private datasets under data/ or experiments/datasets/private; adapters/checkpoints under experiments/checkpoints. These are excluded from Git, not deleted. Obtain the exact authorized internal artifacts or pinned upstream revisions documented in the model manifests, and verify SHA256. Do not substitute another labeled dataset, checkpoint revision or automatically download different models.

Historical VLSP Restaurant split provenance, the cleaned DEV selection protocol and SQL-v2 correction are documented in DATASET_AUDIT.md, QWEN_V1_V2_EVALUATION_AUDIT.md and the immutable experiment manifests. A source ZIP without a real source commit, original permitted labeled files and exact frozen split hashes does not establish full training reproducibility. This extraction lacks genuine Git history; do not replace historical code hashes with hashes of this formatting refactor.

## Training is a separate, explicitly authorized workflow

No training, inference, hyperparameter sweep or index construction ran during this task. Use an independently prepared research/GPU environment with experiments/requirements-research-direct.txt, exact permitted datasets, pinned upstream model revisions and a newly reviewed campaign/output namespace. Current common.py is intentionally bound to the historical defense_20261124_v1 namespace; it is not a generic safe new-campaign launcher. Do not run historical entrypoints against accepted checkpoint/output directories.

After separately reviewing a new campaign-isolation configuration, the relevant entrypoints are experiments.scripts.train_campaign_baselines, train_campaign_phobert and qwen_campaign_v2. Their Python -m invocations must only be executed after that review; no current training command is authorized by this guide. Keep locked TEST immutable; use DEV for selection, retain negative results and do not tune against TEST. No training/W&B-upload workflow is present in push/PR CI.

## Local private configuration and W&B

Use existing private .env.demo/.env.local and logs/.env.wandb where already configured. Never overwrite accepted credentials or volume mappings with templates. On a new authorized installation, use the corresponding .env.example templates and supply secrets privately. Real environments, private keys, caches and artifacts remain excluded.

W&B project foody-intelligence-aip491 and its 64 preserved runs are completed historical evidence. Read local presentation_receipt.json for the existing URLs. Do not create duplicate runs, synchronize history or re-upload results as part of CI/reproduction checks. Configure WANDB_API_KEY and WANDB_ENTITY privately only for separately authorized future work; normal CI sets WANDB_MODE=disabled. Future presentation names use foody-*; immutable legacy IDs and paths remain traceable.

## Local demo and optional services

After confirming the exact authorized data/model manifests and existing stable .env.demo volume configuration, manual local startup commands are Set-ExecutionPolicy -Scope Process Bypass, .\setup_demo.ps1 and .\start_demo.ps1 from this same project. They were not run in this task. Model/data assets are external to Git; local runtime is not expected to start from source alone without them. Do not reset or duplicate volumes.

Airflow DAG structure is tested with mocks, not by scheduling production DAGs. dbt parse/compile helpers use dummy credentials, denied network and isolated targets. Never use dbt build, migration scripts, cloud DAG triggers or replay to make CI green. Use GITHUB_DEPLOYMENT_SAFETY.md for later authorization.

## Interpretation of evidence

New local source tests are not new model-quality or cloud acceptance results. Preserve: SQL-v1 INVALID; SQL-v2 strict 0/24 for untuned and both adapters; historical Sales 25/25, Cross 24/25; unresolved C19; no statistically established Hybrid superiority. No GPU, clean-machine startup, Docker image build or live-cloud acceptance was executed here.

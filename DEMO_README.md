# Foody Intelligence portable Windows demo

Requires Windows 10/11, Windows PowerShell 5.1 or later, and Docker Desktop with the Linux engine and Docker Compose v2. Start Docker Desktop first. Recommend 16 GB RAM (24 GB preferred), at least 8 GB allocated to Docker, and 30 GB free disk space for the ZIP, extraction, images and database. The drive holding Docker Desktop's Linux disk (usually C:) must also have at least 15 GB free during the first image build. First setup needs internet for Docker images and Python packages; runtime model files are included and training is never part of setup.

Extract the ZIP once. Open PowerShell in the extracted folder.

First run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup_demo.ps1
```

Later:

```powershell
.\start_demo.ps1
```

Stop:

```powershell
.\stop_demo.ps1
```

| Service | URL |
| --- | --- |
| Business Intelligence | http://localhost:8501 |
| Ordering Web | http://localhost:8502 |
| Backend API | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Airflow | http://localhost:8088 |

Business Intelligence has one continuous Sales and Reviews page, expandable Ask AI, and a separate System Monitor. All restaurants are selectable; only IDs 2642, 1803 and 145 carry a star and support live ordering. Ordering supports menu variants, cart, checkout, status tracking, cancellation before delivery and one review after delivery. Only Delivered orders add delivered revenue. Review relevance routing can skip PhoBERT and display NOT RELEVANT; the source proxy is weakly supervised and its uncertainty is disclosed.

Local passwords are generated in `.env.demo`; keep this private file between starts. Grafana uses user `admin` and `FOODY_GRAFANA_PASSWORD` from that file. Airflow standalone generates its own login; its container logs provide login instructions. All packaged DAGs start paused. Unpause/trigger only when you intend to run them.

Snowflake = NOT_CONFIGURED unless you provide your own credentials. Local operation does not require AWS or Snowflake. Cloud source, dbt and documentation are included; private environment files and keys are excluded.

Setup reuses the stable `foody-full-demo` project, persistent volumes and initialized database. A second setup skips restore and idempotently seeds the existing menu. Do not run a different extraction concurrently on the same ports. The reserved `foody-full-demo-validation` identity is used only for release verification with isolated volumes.

`reset_demo.ps1 -ConfirmReset` deletes this demo's database/monitoring volumes; use only when you intend to restore the packaged database from scratch. It does not delete model or data files. For lower memory use, pass `-WithAirflow:$false` to setup/start/stop consistently.

Completed thesis results are in `experiments/vlsp2018_absa/reports/FINAL_RESULTS.md`. The portable package contains predictions, metrics, figures, frozen manifests, baseline inspection artifacts and checkpoint metadata. Research PhoBERT weights, optimizer/resume bundles, training caches and duplicate Hugging Face caches are excluded; production PhoBERT is unchanged. Retraining is optional research work requiring a separately provisioned environment, never a demo setup step.

See `reports/portable/PACKAGE_ACCEPTANCE.json` for measured release validation and `docs/LIVE_ORDERING_DEMO.md` for the live demonstration flow.


## Final portable baseline

The bundled fresh database snapshot contains 405,409 orders, 20,862 reviews and
60,264 aspect rows, including all 5,400 reconciled Sales/Review pairs and the
213 deterministic collision mappings. BM25 and Chroma each contain 20,528 IDs.
The later post-acceptance test pair identified in `database/snapshot_manifest.json`
is excluded only from the portable snapshot; the working/live database was not
modified. Production PhoBERT weights are packaged; experimental retrained weights
and optimizer/resume caches are excluded, with completed experiment outputs retained.

Windows PowerShell 5.1+, Docker Desktop and Docker Compose are required. From the
extracted project folder run `Set-ExecutionPolicy -Scope Process Bypass`, then
`.\setup_demo.ps1`. Later use `.\start_demo.ps1` and `.\stop_demo.ps1`.
Setup creates private local passwords in `.env.demo`; do not distribute that file.
The stable project name is `foody-full-demo`; repeated runs reuse its volumes.
Images and Python packages must be available locally for offline setup. Initial
image/dependency acquisition may require Internet access. Model/tokenizer loading
is offline and uses the bundled runtime assets. Cloud remains NOT_CONFIGURED
unless credentials are supplied externally. All bundled Airflow DAGs are paused
at creation; do not enable cloud DAGs until real cloud configuration is ready.

Release-validation evidence and final ZIP SHA256 are saved beside the ZIP after
its single clean-extraction acceptance; earlier reports inside the package are
historical source-acceptance evidence, not claims about a future recipient run.

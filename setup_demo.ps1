param([switch]$WithAirflow = $true, [switch]$RebuildImages, [switch]$Validation)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker Desktop and Docker Compose are required.'
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop is not running.' }

function New-DemoPassword {
    # Use the instance API available in Windows PowerShell 5.1 / .NET Framework.
    $bytes = New-Object byte[] 18
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        return [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally {
        $rng.Dispose()
    }
}

if (-not (Test-Path -LiteralPath '.env.demo' -PathType Leaf)) {
    $volumePrefix = 'foody_full_demo'
    $projectName = 'foody-full-demo'
    if ($Validation) {
        $volumePrefix = 'foody_full_demo_validation'
        $projectName = 'foody-full-demo-validation'
    }
    $dbPassword = New-DemoPassword
    $grafanaPassword = New-DemoPassword
    # Recover the stable deployment's settings if its env file was removed.
    # Never choose a new project/volume identity or rotate an existing DB password.
    $existingPostgres = @(docker ps -aq --filter "label=com.docker.compose.project=$projectName" `
        --filter 'label=com.docker.compose.service=postgres')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect existing stable PostgreSQL.' }
    if ($existingPostgres.Count -gt 1) { throw 'Multiple stable PostgreSQL containers found.' }
    if ($existingPostgres.Count -eq 1) {
        $postgresConfig = (docker inspect $existingPostgres[0] | ConvertFrom-Json)[0]
        $postgresVolume = @($postgresConfig.Mounts | Where-Object {
            $_.Destination -eq '/var/lib/postgresql/data' -and $_.Type -eq 'volume'
        })
        if ($postgresVolume.Count -ne 1 -or $postgresVolume[0].Name -notmatch '_postgres$') {
            throw 'Cannot safely recover PostgreSQL volume prefix; restore .env.demo.'
        }
        $volumePrefix = $postgresVolume[0].Name -replace '_postgres$', ''
        $dbPassword = ($postgresConfig.Config.Env | Where-Object {
            $_ -like 'POSTGRES_PASSWORD=*'
        }) -replace '^POSTGRES_PASSWORD=', ''
        $existingGrafana = @(docker ps -aq --filter "label=com.docker.compose.project=$projectName" `
            --filter 'label=com.docker.compose.service=grafana')
        if ($existingGrafana.Count -ne 1) { throw 'Restore .env.demo to preserve Grafana credentials.' }
        $grafanaConfig = (docker inspect $existingGrafana[0] | ConvertFrom-Json)[0]
        $grafanaPassword = ($grafanaConfig.Config.Env | Where-Object {
            $_ -like 'GF_SECURITY_ADMIN_PASSWORD=*'
        }) -replace '^GF_SECURITY_ADMIN_PASSWORD=', ''
        if (-not $dbPassword -or -not $grafanaPassword) { throw 'Cannot recover demo credentials.' }
    }
    @("COMPOSE_PROJECT_NAME=$projectName",
      "FOODY_DEMO_VOLUME_PREFIX=$volumePrefix",
      "FOODY_DB_PASSWORD=$dbPassword",
      "FOODY_GRAFANA_PASSWORD=$grafanaPassword",
      'FOODY_BASE_IMAGE=foody-demo-base:local') |
        Set-Content -LiteralPath '.env.demo' -Encoding utf8
}
if ($Validation) {
    $validationPorts = @('FOODY_API_PORT=18000','FOODY_BI_PORT=18501','FOODY_ORDERING_PORT=18502',
        'FOODY_QWEN_PORT=18193','FOODY_POSTGRES_PORT=15433','FOODY_PROMETHEUS_PORT=19090',
        'FOODY_GRAFANA_PORT=13000','FOODY_AIRFLOW_PORT=18088')
    $settingsText = Get-Content -LiteralPath '.env.demo' -Raw
    if ($settingsText -notmatch '(?m)^COMPOSE_PROJECT_NAME=foody-full-demo-validation\s*$') {
        throw 'Validation requires the isolated validation project.'
    }
    if ($settingsText -notmatch '(?m)^FOODY_API_PORT=') {
        $validationPorts | Add-Content -LiteralPath '.env.demo' -Encoding utf8
    }
}
. (Join-Path $PSScriptRoot 'demo_compose.ps1') -WithAirflow:$WithAirflow
if ($WithAirflow) {
    # Stop only a stale Airflow container from this exact working directory.
    $airflowPort = if ($demoSettings['FOODY_AIRFLOW_PORT']) { $demoSettings['FOODY_AIRFLOW_PORT'] } else { '8088' }
    $holders = @(docker ps --filter "publish=$airflowPort" --format '{{.ID}}')
    foreach ($holder in $holders) {
        if (-not $holder) { continue }
        $container = (docker inspect $holder | ConvertFrom-Json)[0]
        $labels = $container.Config.Labels
        if ($labels.'com.docker.compose.project' -eq $demoSettings['COMPOSE_PROJECT_NAME']) { continue }
        if ($labels.'com.docker.compose.service' -eq 'airflow' -and
            $labels.'com.docker.compose.project.working_dir' -eq $PSScriptRoot) {
            docker stop $holder
            if ($LASTEXITCODE -ne 0) { throw 'Could not stop stale Airflow container.' }
        } else { throw 'Airflow port is held by another project. Preserve it and configure FOODY_AIRFLOW_PORT in .env.demo.' }
    }
}
$required = @('models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf',
    'models/tfidf_logreg.joblib', 'models/aspect_tfidf.joblib',
    'models/phobert_absa/absa.pt', 'models/phobert_absa/tokenizer/vocab.txt',
    'models/phobert_absa/backbone_config/config.json',
    'models/phobert_absa/relevance.joblib',
    'models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q',
    'models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0/model_optimized.onnx',
    'models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0/tokenizer.json',
    'config/live_demo_menu.json',
    'data/foody/source/order_cleaning.csv',
    'data/foody/source/data_2025_2026.csv',
    'data/foody/processed/reviews_2025_2026_enriched.parquet',
    'data/foody/vector_store_review_2025_2026/index_manifest.json',
    'data/foody/lexical_index_review_2025_2026/reviews.sqlite',
    'database/foody.dump', 'database/snapshot_manifest.json')
foreach ($path in $required) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing packaged artifact: $path" }
}
docker compose @compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed.' }
New-Item -ItemType Directory -Force -Path state,logs,'outputs/airflow' | Out-Null
docker compose @compose up -d postgres
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL startup failed.' }
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    docker compose @compose exec -T postgres pg_isready -h 127.0.0.1 -U foody -d foody *> $null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw 'PostgreSQL did not become ready.' }
$restoredThisRun = $false
$counts = (docker compose @compose exec -T postgres psql -U foody -d foody -At -c `
    "SELECT CASE WHEN to_regclass('public.fact_order') IS NULL THEN 'empty' ELSE 'loaded' END;").Trim()
if ($counts -ne 'loaded') {
    $snapshot = Get-Content -LiteralPath 'database/snapshot_manifest.json' -Raw | ConvertFrom-Json
    if ((Get-FileHash -LiteralPath 'database/foody.dump' -Algorithm SHA256).Hash.ToLowerInvariant() -ne $snapshot.dump_sha256) {
        throw 'Portable database dump checksum mismatch.'
    }
    docker compose @compose cp database/foody.dump postgres:/tmp/foody.dump
    if ($LASTEXITCODE -ne 0) { throw 'Database dump copy failed.' }
    docker compose @compose exec -T postgres pg_restore -U foody -d foody `
        --no-owner --no-privileges /tmp/foody.dump
    if ($LASTEXITCODE -ne 0) { throw 'Database restore failed.' }
    $restoredThisRun = $true
} else {
    Write-Host 'Existing demo database found; restore skipped.'
}
$dbCounts = (docker compose @compose exec -T postgres psql -U foody -d foody -At -c `
    "SELECT (SELECT COUNT(*) FROM fact_order o WHERE source='historical' AND COALESCE(to_jsonb(o)->>'source_dataset','') <> 'paired_3restaurant_2025_2026'), (SELECT COUNT(*) FROM fact_review_v2 r WHERE source='historical' AND COALESCE(to_jsonb(r)->>'source_dataset','') <> 'paired_3restaurant_2025_2026');").Trim()
if ($dbCounts -ne '400000|15456') { throw "Unexpected historical database counts: $dbCounts" }
if ($restoredThisRun) {
    $restoredCounts = (docker compose @compose exec -T postgres psql -U foody -d foody -At -c `
        'SELECT (SELECT COUNT(*) FROM fact_order),(SELECT COUNT(*) FROM fact_review_v2),(SELECT COUNT(*) FROM fact_review_aspect);').Trim()
    if ($restoredCounts -ne '405409|20862|60264') { throw "Portable snapshot counts differ: $restoredCounts" }
}
# Reuse the dependency base; the next build always copies current app source.
# A fresh recipient builds it once. -RebuildImages explicitly refreshes dependencies.
docker image inspect foody-demo-base:local *> $null
if ($RebuildImages -or $LASTEXITCODE -ne 0) {
    docker build -f Dockerfile.rag -t foody-demo-base:local .
    if ($LASTEXITCODE -ne 0) { throw 'Base application image build failed.' }
}
$env:FOODY_BASE_IMAGE = 'foody-demo-base:local'
docker compose @compose build rag-backend
if ($LASTEXITCODE -ne 0) { throw 'DevOps application image build failed.' }
docker tag foody-rag-review2:local foody-ordering:local
if ($LASTEXITCODE -ne 0) { throw 'Ordering image initialization failed.' }
if ($WithAirflow) {
    $airflowInputs = @(Get-ChildItem -LiteralPath src,scripts,dags,sql,config,prompts,'tests/fixtures/airflow' -File -Recurse |
        Where-Object { $_.FullName -notmatch '[\\/]__pycache__[\\/]' } | Sort-Object FullName |
        ForEach-Object { ($_.FullName.Substring($PSScriptRoot.Length) + ':' + (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash) })
    $airflowInputs += @('Dockerfile.airflow','requirements-airflow.txt','qwen_v1.yaml','qwen_v3_3b.yaml') |
        ForEach-Object { $_ + ':' + (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash }
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { $airflowHash = [BitConverter]::ToString($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes(($airflowInputs -join "`n")))).Replace('-', '').ToLowerInvariant() }
    finally { $hasher.Dispose() }
    docker image inspect foody-airflow:2.11.1-local *> $null
    $hasAirflowImage = $LASTEXITCODE -eq 0
    $savedHash = ''
    if ($hasAirflowImage) { $savedHash = ((docker image inspect foody-airflow:2.11.1-local | ConvertFrom-Json)[0]).Config.Labels.'foody.demo.source-hash' }
    if ($RebuildImages -or -not $hasAirflowImage -or $savedHash -ne $airflowHash) {
        $airflowBuild = @('build','--build-arg',"FOODY_AIRFLOW_SOURCE_HASH=$airflowHash")
        if (-not $RebuildImages -and $hasAirflowImage) { $airflowBuild += @('--build-arg','AIRFLOW_BASE_IMAGE=foody-airflow:2.11.1-local') }
        docker compose @compose @airflowBuild airflow
        if ($LASTEXITCODE -ne 0) { throw 'Airflow image build failed.' }
    } else { Write-Host 'Current Airflow image found; build skipped.' }
}

docker compose @compose run --rm -T rag-backend python -m src.ordering.seed
if ($LASTEXITCODE -ne 0) { throw 'Ordering migration or menu seed failed.' }
$services = @('postgres','qwen','rag-backend','streamlit','ordering-web','prometheus','grafana')
if ($WithAirflow) { $services += 'airflow' }
docker compose @compose up -d --wait --wait-timeout 300 @services
if ($LASTEXITCODE -ne 0) { throw 'Demo services did not start.' }
if ($WithAirflow) {
    docker compose @compose exec -T airflow python -m scripts.enable_live_schedules
    if ($LASTEXITCODE -ne 0) { throw 'Live schedules were not registered; inspect Airflow scheduler and retry startup.' }
}
if (-not (Test-Path -LiteralPath 'state/llmops.sqlite')) {
    # Pass Python through stdin so Windows PowerShell 5.1 preserves its quotes.
    'from src.rag.monitoring import record; record("demo_setup", "none", "1", "none", 0, "ready")' |
        docker compose @compose exec -T streamlit python -
    if ($LASTEXITCODE -ne 0) { throw 'Telemetry initialization failed.' }
}
docker compose @compose exec -T -e FOODY_DEMO_RUNTIME=docker streamlit python -m src.cli demo-preflight
if ($LASTEXITCODE -ne 0) { throw 'Packaged demo preflight failed.' }
docker compose @compose ps
Write-Host 'Demo ready: Business Intelligence http://localhost:8501 | Ordering Web http://localhost:8502 | API http://localhost:8000 | Grafana http://localhost:3000 | Prometheus http://localhost:9090 | Airflow http://localhost:8088'

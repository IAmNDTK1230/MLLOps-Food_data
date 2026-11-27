param([string]$Python = $env:FOODY_EXPERIMENT_PYTHON)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $Python) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}
& $Python -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Use the existing Python 3.11+ training environment via -Python or FOODY_EXPERIMENT_PYTHON.' }
$required = @('data/experiments/vlsp2018_restaurant/raw/dataset_manifest.json',
    'experiments/vlsp2018_absa/frozen/split_manifest.json',
    'experiments/vlsp2018_absa/frozen/experiment_config.json')
foreach ($file in $required) { if (-not (Test-Path -LiteralPath $file)) { throw "Frozen experiment input missing: $file. No automatic resplit or redownload performed." } }
function Invoke-ExperimentStep([string[]]$Arguments, [string]$Log) {
    $savedPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $Python -u @Arguments 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath $Log
    $code = $LASTEXITCODE
    $ErrorActionPreference = $savedPreference
    if ($code -ne 0) { throw "Experiment step failed; inspect $Log" }
}
$base = 'experiments/vlsp2018_absa'
$missingBaseline = -not ((Test-Path "$base/baseline_lr/metrics/test_metrics.json") -and (Test-Path "$base/baseline_svm/metrics/test_metrics.json"))
if ($missingBaseline) {
    Invoke-ExperimentStep -Arguments @('scripts/experiments/train_baselines.py') -Log "$base/reports/baseline_continue.log"
} else { Write-Host 'Both completed baseline evaluations retained.' }
if (-not (Test-Path 'models/phobert_absa_retrained/training_config.json')) {
    if (-not (Test-Path "$base/phobert/checkpoints/resume.pt")) { throw 'No completed model or valid resumable bundle; refusing an epoch-zero restart.' }
    Invoke-ExperimentStep -Arguments @('scripts/experiments/train_phobert_absa.py','--resume','--preprocessing','vncorenlp') -Log "$base/reports/training_continue.log"
} else { Write-Host 'Completed eight-epoch PhoBERT training retained.' }
Invoke-ExperimentStep -Arguments @('scripts/experiments/evaluate_completed.py') -Log "$base/reports/final_continue.log"
Write-Host "Results: $base/reports/FINAL_RESULTS.md"

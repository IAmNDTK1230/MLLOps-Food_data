param([string]$EnvFile = '.env.local')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$values = @{}
Get-ChildItem Env: | Where-Object { $_.Name -match '^(AWS_|SNOWFLAKE_|FOODY_S3_)' } | ForEach-Object {
    $values[$_.Name] = $_.Value
}
$text = ''
if (Test-Path -LiteralPath $EnvFile -PathType Leaf) { $text = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $EnvFile).Path) }
$payload = @{environment=$values;env_file_text=$text} | ConvertTo-Json -Compress
# Secret values are stdin only: no CLI arguments, files, images or log output.
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$payload | docker exec -i foody-full-demo-rag-backend-1 python -m scripts.online_preflight_stdin
if ($LASTEXITCODE -ne 0) { throw 'Cloud readiness probe failed; see sanitized status above.' }

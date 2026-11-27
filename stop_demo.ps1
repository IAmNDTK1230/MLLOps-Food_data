param([switch]$WithAirflow = $true)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.env.demo')) { throw 'Run setup_demo.ps1 first.' }
. (Join-Path $PSScriptRoot 'demo_compose.ps1') -WithAirflow:$WithAirflow
docker compose @compose stop
if ($LASTEXITCODE -ne 0) { throw 'Demo stop failed.' }

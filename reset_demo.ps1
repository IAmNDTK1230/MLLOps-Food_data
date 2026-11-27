param([switch]$ConfirmReset)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmReset) { throw 'Pass -ConfirmReset to delete only this demo package isolated volumes.' }
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.env.demo')) { throw 'No demo environment has been created.' }
. (Join-Path $PSScriptRoot 'demo_compose.ps1')
docker compose @compose down --volumes
if ($LASTEXITCODE -ne 0) { throw 'Demo reset failed.' }

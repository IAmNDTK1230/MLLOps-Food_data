param([switch]$WithAirflow = $true)
# Shared by setup/start and stop. Load only this project's persisted settings.
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.env.demo' -PathType Leaf)) {
    throw 'Run setup_demo.ps1 first.'
}
$demoSettings = @{}
foreach ($line in (Get-Content -LiteralPath '.env.demo')) {
    if ($line -match '^([A-Z][A-Z0-9_]*)=(.*)$') {
        $demoSettings[$matches[1]] = $matches[2]
    }
}
if ($demoSettings['COMPOSE_PROJECT_NAME'] -notin @('foody-full-demo', 'foody-full-demo-validation')) {
    throw 'Set COMPOSE_PROJECT_NAME=foody-full-demo in .env.demo; preserve existing volume names and credentials.'
}
if ($demoSettings['COMPOSE_PROJECT_NAME'] -eq 'foody-full-demo-validation' -and
    $demoSettings['FOODY_DEMO_VOLUME_PREFIX'] -ne 'foody_full_demo_validation') {
    throw 'Validation must use its isolated foody_full_demo_validation volumes.'
}
foreach ($key in $demoSettings.Keys) {
    [Environment]::SetEnvironmentVariable($key, $demoSettings[$key], 'Process')
}
# Explicit private environment file, parsed as data rather than evaluated code.
if (Test-Path -LiteralPath '.env.local' -PathType Leaf) {
    foreach ($line in (Get-Content -LiteralPath '.env.local' -Encoding UTF8)) {
        if ($line -match '^((?:AWS_|SNOWFLAKE_|FOODY_AI_|FOODY_CROSS_|FOODY_LIVE_|FOODY_ORDERING_|FOODY_PUBLIC_|FOODY_S3_|FOODY_CLOUD_)[A-Z0-9_]*)=(.*)$') {
            $privateKey = $matches[1]
            $privateValue = $matches[2].Trim().Trim('"').Trim("'")
            [Environment]::SetEnvironmentVariable($privateKey, $privateValue, 'Process')
        }
    }
}
$compose = @('--project-name', $demoSettings['COMPOSE_PROJECT_NAME'], '--env-file', '.env.demo',
    '-f', 'docker-compose.yml', '-f', 'docker-compose.devops.yml', '-f', 'docker-compose.demo.yml')
if ($WithAirflow) { $compose += @('-f', 'docker-compose.airflow.yml', '--profile', 'airflow') }

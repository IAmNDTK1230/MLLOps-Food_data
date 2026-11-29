#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$ProjectRoot,
    [Parameter(Mandatory=$true)][string]$ImageRef,
    [Parameter(Mandatory=$true)][string]$CommitSha,
    [switch]$Execute
)
$ErrorActionPreference='Stop'
if($ImageRef -cnotmatch '^ghcr.io/[a-z0-9._/-]+@sha256:[a-f0-9]{64}$' -or $CommitSha -cnotmatch '^[a-f0-9]{40}$'){throw 'Immutable reviewed image/commit required.'}
if(-not $Execute){Write-Host 'DRY RUN: only rag-backend, ordering-web and streamlit; no container or data changes.';return}
$target=(Resolve-Path -LiteralPath $ProjectRoot).Path
if(-not (Test-Path -LiteralPath (Join-Path $target 'demo_compose.ps1'))){throw 'Existing Foody deployment root required.'}
. (Join-Path $target 'demo_compose.ps1')
if($demoSettings['COMPOSE_PROJECT_NAME'] -ne 'foody-full-demo'){throw 'Only the reviewed existing project is supported.'}
$services=@('rag-backend','ordering-web','streamlit')
$previous=@{};$mounts=@{};$previousVersions=@{}
foreach($service in $services){
    $name='foody-full-demo-'+$service+'-1'
    $raw=& docker inspect $name
    if($LASTEXITCODE){throw 'All existing application containers must be inspectable before deployment.'}
    $c=($raw | ConvertFrom-Json)[0]
    if($c.Config.Labels.'com.docker.compose.project' -ne 'foody-full-demo' -or $c.Config.Labels.'com.docker.compose.service' -ne $service){throw 'Container ownership mismatch.'}
    $tag='foody-rollback/'+$service+':'+$c.Image.Substring(7,12)
    & docker tag $c.Image $tag
    if($LASTEXITCODE){throw 'Cannot preserve rollback image.'}
    $previous[$service]=$tag
    $oldVersion=@($c.Config.Env | Where-Object {$_ -like 'GIT_SHA=*'})
    $previousVersions[$service]=if($oldVersion.Count){$oldVersion[0].Substring(8)}else{''}
    $mounts[$service]=($c.Mounts | Select-Object Type,Source,Destination,RW | Sort-Object Destination | ConvertTo-Json -Compress)
    Write-Host ('Rollback '+$service+' = '+$tag)
}
& docker pull $ImageRef
if($LASTEXITCODE){throw 'Image pull failed; existing containers were not changed.'}
$override=[IO.Path]::GetTempFileName()
function Apply-Images($images,$versions){
    $lines=@('services:')
    foreach($service in $services){
        $versionJson=ConvertTo-Json -InputObject ([string]$versions[$service]) -Compress
        $lines+=('  '+$service+':');$lines+=('    image: '+$images[$service]);$lines+=('    environment:');$lines+=('      GIT_SHA: '+$versionJson)
    }
    [IO.File]::WriteAllLines($override,$lines,(New-Object Text.UTF8Encoding($false)))
    & docker compose @compose -f $override config --quiet
    if($LASTEXITCODE){throw 'Compose validation failed.'}
    & docker compose @compose -f $override up -d --no-deps --no-build --pull never rag-backend ordering-web streamlit
    if($LASTEXITCODE){throw 'Application recreation failed.'}
}
try {
    $next=@{};$versions=@{};foreach($service in $services){$next[$service]=$ImageRef;$versions[$service]=$CommitSha}
    Apply-Images $next $versions
    $checks=@(@('FOODY_API_PORT','8000','/health'),@('FOODY_ORDERING_PORT','8502','/_stcore/health'),@('FOODY_BI_PORT','8501','/_stcore/health'))
    $ok=$false
    for($attempt=0;$attempt -lt 24;$attempt++){
        $ok=$true
        foreach($check in $checks){
            $port=[Environment]::GetEnvironmentVariable($check[0],'Process');if(-not $port){$port=$check[1]}
            try{$r=Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:'+$port+$check[2]) -TimeoutSec 3;if($r.StatusCode -ne 200){$ok=$false}}catch{$ok=$false}
        }
        if($ok){break};Start-Sleep -Seconds 5
    }
    if(-not $ok){throw 'Post-deployment HTTP checks failed.'}
    foreach($service in $services){
        $c=((& docker inspect ('foody-full-demo-'+$service+'-1')) | ConvertFrom-Json)[0]
        $current=($c.Mounts | Select-Object Type,Source,Destination,RW | Sort-Object Destination | ConvertTo-Json -Compress)
        if($current -ne $mounts[$service]){throw 'Runtime mounts changed.'}
    }
    Write-Host 'Application HTTP/mount checks PASS. No model-generation or cloud-write smoke was run.'
} catch {
    Write-Warning 'Deployment did not pass. Restoring captured application images only.'
    Apply-Images $previous $previousVersions
    throw 'Deployment failed; rollback was requested. Operator must verify rollback health.'
} finally {Remove-Item -LiteralPath $override -ErrorAction SilentlyContinue}

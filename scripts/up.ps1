[CmdletBinding()]
param(
    [switch]$Build,
    [int]$TimeoutSeconds = 120
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$composeArgs = @('-f', $composeFile, 'up', '-d')
if ($Build) {
    $composeArgs += '--build'
}

Write-Step 'Starting walmart-omni-scm stack via Docker Compose...'
docker compose @composeArgs
if ($LASTEXITCODE -ne 0) {
    throw "docker compose up failed with exit code $LASTEXITCODE."
}

$orderPort = if ($env:ORDER_API_PORT) { $env:ORDER_API_PORT } else { '8001' }
$invPort = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }

$healthUrls = @(
    "http://localhost:$orderPort/health",
    "http://localhost:$invPort/health"
)

$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
foreach ($url in $healthUrls) {
    Write-Step "Waiting for $url ..."
    $ready = $false

    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-RestMethod -Uri $url -Method Get -TimeoutSec 3
            if ($resp.status -eq 'ok') {
                $ready = $true
                break
            }
        }
        catch {
            Start-Sleep -Seconds 2
        }
    }

    if (-not $ready) {
        throw "Service health check timed out for $url after ${TimeoutSeconds}s."
    }
}

Write-Step 'All core services are up and healthy.'
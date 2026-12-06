[CmdletBinding()]
param(
    [string]$ModelType = 'random_forest',
    [switch]$SyncReorderPoints
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$envFile = Join-Path $root '.env'
$invPort = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }

Write-Step "Training demand forecast model ($ModelType)..."
$trainArgs = @(
    '--env-file', $envFile,
    '-f', $composeFile,
    'run', '--rm', 'forecast-ai',
    'python', 'pipeline/train.py',
    '--input-dir', '/app/data/raw',
    '--output-dir', '/app/data/processed',
    '--artifacts-dir', '/app/services/forecast-ai/artifacts',
    '--model-type', $ModelType
)
docker compose @trainArgs
if ($LASTEXITCODE -ne 0) {
    throw "Forecast training failed with exit code $LASTEXITCODE."
}

Write-Step 'Generating SKU reorder recommendations...'
$predictArgs = @(
    '--env-file', $envFile,
    '-f', $composeFile,
    'run', '--rm', 'forecast-ai',
    'python', 'pipeline/predict.py',
    '--artifacts-dir', '/app/services/forecast-ai/artifacts',
    '--features-path', '/app/data/processed/features.csv',
    '--output-path', '/app/data/processed/reorder_recommendations.json'
)
docker compose @predictArgs
if ($LASTEXITCODE -ne 0) {
    throw "Forecast prediction failed with exit code $LASTEXITCODE."
}

if ($SyncReorderPoints) {
    $recFile = Join-Path $root 'data/processed/reorder_recommendations.json'
    if (-not (Test-Path -LiteralPath $recFile)) {
        throw "Missing recommendations file at '$recFile'."
    }

    Write-Step 'Syncing AI reorder recommendations into inventory-scm...'
    $body = Get-Content -LiteralPath $recFile -Raw
    $syncReq = @{
        Uri         = "http://localhost:$invPort/inventory/reorder-points"
        Method      = 'Post'
        ContentType = 'application/json'
        Body        = $body
        TimeoutSec  = 10
    }
    $result = Invoke-RestMethod @syncReq
    Write-Step "Updated $($result.updated_count) store/SKU reorder points."
}

Write-Step 'Forecast pipeline complete.'
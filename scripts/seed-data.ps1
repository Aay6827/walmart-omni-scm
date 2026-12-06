[CmdletBinding()]
param(
    [int]$Stores = 5,
    [int]$Skus = 25,
    [int]$Days = 90,
    [int]$Seed = 42
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$envFile = Join-Path $root '.env'
$invPort = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }

Write-Step "Generating synthetic retail & supply chain dataset (stores=$Stores, skus=$Skus, days=$Days)..."
$runArgs = @(
    '--env-file', $envFile,
    '-f', $composeFile,
    'run', '--rm', 'forecast-ai',
    'python', 'pipeline/generate_data.py',
    '--stores', "$Stores",
    '--skus', "$Skus",
    '--days', "$Days",
    '--seed', "$Seed",
    '--out-dir', '/app/data/raw'
)
docker compose @runArgs

if ($LASTEXITCODE -ne 0) {
    throw "Dataset generation failed with exit code $LASTEXITCODE."
}

Write-Step 'Seeding initial inventory balances into inventory-scm...'
$seedPayload = @{
    stores = $Stores
    skus   = $Skus
    seed   = $Seed
} | ConvertTo-Json -Compress

$seedReq = @{
    Uri         = "http://localhost:$invPort/inventory/seed"
    Method      = 'Post'
    ContentType = 'application/json'
    Body        = $seedPayload
}
Invoke-RestMethod @seedReq | Out-Null

Write-Step 'Seed data generation and inventory initialization complete.'
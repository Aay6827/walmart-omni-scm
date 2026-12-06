[CmdletBinding()]
param()

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$envFile = Join-Path $root '.env'

$services = @('order-api', 'inventory-scm', 'forecast-ai')
foreach ($svc in $services) {
    Write-Step "Running pytest in $svc..."
    $testArgs = @(
        '--env-file', $envFile,
        '-f', $composeFile,
        'run', '--rm',
        '-e', 'PYTHONPATH=/app',
        '--entrypoint', 'pytest',
        $svc,
        '-q'
    )
    docker compose @testArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Unit tests failed for $svc with exit code $LASTEXITCODE."
    }
}

Write-Step 'All service test suites passed.'
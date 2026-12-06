[CmdletBinding()]
param(
    [switch]$CleanVolumes
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$composeArgs = @('-f', $composeFile, 'down')
if ($CleanVolumes) {
    $composeArgs += '-v'
}

Write-Step 'Stopping walmart-omni-scm stack...'
docker compose @composeArgs
if ($LASTEXITCODE -ne 0) {
    throw "docker compose down failed with exit code $LASTEXITCODE."
}

Write-Step 'Stack stopped.'
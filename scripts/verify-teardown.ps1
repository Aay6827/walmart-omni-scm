[CmdletBinding()]
param(
    [switch]$RemoveVolumes
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'docker'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$downScript = Join-Path $root 'scripts/down.ps1'
Write-Step 'Running down.ps1 to stop and remove stack services...'
if ($RemoveVolumes) {
    powershell -ExecutionPolicy Bypass -File $downScript -Volumes
}
else {
    powershell -ExecutionPolicy Bypass -File $downScript
}

$composeFile = Join-Path $root 'infra/docker-compose.yml'
$envFile = Join-Path $root '.env'
$psArgs = @('--env-file', $envFile, '-f', $composeFile, 'ps', '-a', '--format', 'json')
$rawPs = docker compose @psArgs

$remaining = @()
if ($rawPs) {
    foreach ($line in ($rawPs -split "`n")) {
        $trimmed = $line.Trim()
        if ($trimmed) {
            $remaining += ($trimmed | ConvertFrom-Json)
        }
    }
}

Write-Step "Remaining Compose containers: $($remaining.Count)"
if ($remaining.Count -eq 0) {
    Write-Step 'Teardown verified: no project containers remain.'
}
else {
    $remaining | Select-Object Name, Service, State | Format-Table -AutoSize
}
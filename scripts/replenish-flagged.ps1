[CmdletBinding()]
param(
    [int]$StoreId = 0,
    [int]$DefaultAddQuantity = 50
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'Invoke-RestMethod'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$invPort = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }
$csvPath = Join-Path $root 'data/exports/inventory.csv'

if (-not (Test-Path -LiteralPath $csvPath)) {
    throw "Inventory export not found at $csvPath. Run scripts/export-powerbi.ps1 first."
}

$flagged = @(Import-Csv -LiteralPath $csvPath | Where-Object {
    $_.replenishment_needed -eq 'True' -and ($StoreId -eq 0 -or [int]$_.store_id -eq $StoreId)
})

Write-Step "Found $($flagged.Count) flagged SKU rows to replenish..."
$replenishedCount = 0

foreach ($row in $flagged) {
    $sId = [int]$row.store_id
    $sku = [string]$row.sku_id
    $rop = [int]$row.reorder_point
    $onHand = [int]$row.on_hand
    $qty = [Math]::Max($DefaultAddQuantity, ($rop * 2) - $onHand)

    $body = @{
        store_id     = $sId
        sku_id       = $sku
        add_quantity = $qty
    } | ConvertTo-Json

    $null = Invoke-RestMethod -Uri "http://localhost:$invPort/inventory/replenish" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 5
    $replenishedCount++
}

Write-Step "Replenished $replenishedCount store/SKU records."
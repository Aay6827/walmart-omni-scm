[CmdletBinding()]
param()

. (Join-Path $PSScriptRoot 'lib/common.ps1')

Assert-CommandExists -Name 'Invoke-RestMethod'
$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$orderPort = if ($env:ORDER_API_PORT) { $env:ORDER_API_PORT } else { '8001' }
$invPort   = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }
$outDir    = Join-Path $root 'data/exports'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

Write-Step 'Exporting store/SKU inventory to CSV...'
$inv = Invoke-RestMethod -Uri "http://localhost:$invPort/inventory" -Method Get -TimeoutSec 5
@($inv.items) | Export-Csv -Path (Join-Path $outDir 'inventory.csv') -NoTypeInformation -Encoding UTF8

Write-Step 'Exporting confirmed orders to CSV...'
$ord = Invoke-RestMethod -Uri "http://localhost:$orderPort/orders" -Method Get -TimeoutSec 5
$flatOrders = foreach ($o in @($ord.orders)) {
    foreach ($it in @($o.items)) {
        [PSCustomObject]@{
            order_id             = $o.order_id
            store_id             = $o.store_id
            status               = $o.status
            sku_id               = $it.sku_id
            on_hand_after        = $it.on_hand
            reorder_point        = $it.reorder_point
            replenishment_needed = $it.replenishment_needed
        }
    }
}
@($flatOrders) | Export-Csv -Path (Join-Path $outDir 'orders.csv') -NoTypeInformation -Encoding UTF8

$recJson = Join-Path $root 'data/processed/reorder_recommendations.json'
if (Test-Path -LiteralPath $recJson) {
    Write-Step 'Exporting AI reorder recommendations to CSV...'
    $recData = Get-Content -LiteralPath $recJson -Raw | ConvertFrom-Json
    @($recData.recommendations) | Export-Csv -Path (Join-Path $outDir 'reorder_recommendations.csv') -NoTypeInformation -Encoding UTF8
}

Write-Step "Power BI CSV exports saved under $outDir"
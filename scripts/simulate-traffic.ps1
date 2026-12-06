[CmdletBinding()]
param(
    [int]$OrderCount = 20,
    [int]$StoreId = 1,
    [int]$MaxSkuId = 10,
    [int]$DelayMs = 150
)

. (Join-Path $PSScriptRoot 'lib/common.ps1')

$root = Get-ProjectRoot
Import-DotEnv -Path (Join-Path $root '.env')

$orderPort = if ($env:ORDER_API_PORT) { $env:ORDER_API_PORT } else { '8001' }
$invPort = if ($env:INVENTORY_SCM_PORT) { $env:INVENTORY_SCM_PORT } else { '8002' }

$rng = New-Object System.Random
$succeeded = 0
$failed = 0

Write-Step "Simulating $OrderCount orders for store $StoreId..."

for ($i = 1; $i -le $OrderCount; $i++) {
    $skuId = $rng.Next(1, $MaxSkuId + 1)
    $qty = $rng.Next(1, 12)

    $payload = @{
        store_id = $StoreId
        items    = @(
            @{
                sku_id   = "SKU-$skuId"
                quantity = $qty
            }
        )
    } | ConvertTo-Json -Depth 4 -Compress

    $orderReq = @{
        Uri         = "http://localhost:$orderPort/orders"
        Method      = 'Post'
        ContentType = 'application/json'
        Body        = $payload
        TimeoutSec  = 5
    }

    try {
        $order = Invoke-RestMethod @orderReq
        $succeeded++
        Write-Host "  [$i/$OrderCount] Placed order $($order.order_id) (SKU-$skuId x $qty)" -ForegroundColor Green
    }
    catch {
        $failed++
        Write-Warning "  [$i/$OrderCount] Order failed for SKU-$skuId (qty=$qty): $($_.Exception.Message)"
    }

    if ($DelayMs -gt 0 -and $i -lt $OrderCount) {
        Start-Sleep -Milliseconds $DelayMs
    }
}

Write-Step "Traffic simulation finished: $succeeded succeeded, $failed failed."

try {
    $alertReq = @{
        Uri        = "http://localhost:$invPort/inventory/replenishment-alerts?store_id=$StoreId"
        Method     = 'Get'
        TimeoutSec = 5
    }
    $alerts = Invoke-RestMethod @alertReq
    $alertCount = @($alerts).Count
    Write-Step "Active replenishment alerts for store $StoreId : $alertCount"
}
catch {
    Write-Warning "Could not fetch replenishment alerts: $($_.Exception.Message)"
}
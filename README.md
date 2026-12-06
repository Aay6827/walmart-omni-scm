# walmart-omni-scm

End-to-end omnichannel retail order management, supply chain inventory control, demand forecasting, Prometheus observability, and CI/CD reference architecture built with **FastAPI**, **Python**, **PostgreSQL 16**, **Redis 7**, **Docker Compose**, **Prometheus**, **GitHub Actions**, and **PowerShell**.

## Architecture Overview

- **`order-api` (FastAPI, port `8001`):** Accepts customer orders (`POST /orders`), deducts stock via `inventory-scm`, persists orders/items in PostgreSQL, publishes `orders.placed` events to Redis, and exposes `/metrics`.
- **`inventory-scm` (FastAPI, port `8002`):** Seeds store/SKU stock (`POST /inventory/seed`), handles stock deductions (`POST /inventory/deduct`) and replenishment (`POST /inventory/replenish`), syncs AI reorder points (`POST /inventory/reorder-points`), raises low-stock alerts (`GET /inventory/replenishment-alerts`), persists state in PostgreSQL, and exposes `/metrics`.
- **`forecast-ai` (`pandas`, `scikit-learn`):** Generates synthetic multi-store retail sales (`11,250` rows across `5` stores × `25` SKUs × `90` days), engineers lag/rolling features, trains a `RandomForestRegressor` demand model (`Val MAE: 2.384`), and outputs `125` SKU reorder recommendations.
- **Infrastructure & Observability:** PostgreSQL 16 (`5432`), Redis 7 (`6379`), Prometheus (`9091:9090`), and GitHub Actions CI (`.github/workflows/ci.yml`).

## PowerShell Control Plane

| Script | Purpose |
| :--- | :--- |
| `scripts/up.ps1` | Builds and starts the Docker Compose stack and waits for service health checks |
| `scripts/seed-data.ps1` | Generates synthetic retail sales data and seeds initial store/SKU inventory |
| `scripts/train-forecast.ps1` | Trains the demand forecast model, generates recommendations, and optionally syncs reorder points (`-SyncReorderPoints`) |
| `scripts/simulate-traffic.ps1` | Simulates retail orders and checks active replenishment alerts |
| `scripts/test.ps1` | Runs `pytest` unit test suites across `order-api`, `inventory-scm`, and `forecast-ai` |
| `scripts/down.ps1` | Stops and removes Compose services and networks |

## Resume & Portfolio Highlights

- Architected a multi-service omnichannel retail and supply chain platform (`order-api`, `inventory-scm`, `forecast-ai`) backed by PostgreSQL 16 and Redis 7, orchestrated locally via modular PowerShell scripts and Docker Compose.
- Built a demand forecasting and dynamic reorder-point pipeline (`RandomForestRegressor`, `Val MAE: 2.384`) generating 125 store/SKU recommendations and syncing thresholds live into inventory replenishment workflows.
- Instrumented microservices with Prometheus counters and histograms (`omni_orders_created_total`, `omni_stock_deductions_total`, `omni_low_stock_alerts_total`, `omni_reorder_points_synced_total`, `omni_order_latency_seconds`), automated `pytest` suites, and GitHub Actions CI validation.
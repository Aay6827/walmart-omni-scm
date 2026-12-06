from fastapi.testclient import TestClient
from app.main import app, STOCK, REPLENISH_ALERTS

client = TestClient(app)


def test_seed_deduct_replenish_and_reorder_sync():
    STOCK.clear()
    REPLENISH_ALERTS.clear()

    seed_resp = client.post("/inventory/seed", json={"stores": 1, "skus": 2, "seed": 42})
    assert seed_resp.status_code == 200
    assert seed_resp.json()["seeded_records"] == 2

    sync_resp = client.post(
        "/inventory/reorder-points",
        json={
            "recommendations": [
                {"store_id": 1, "sku_id": "SKU-1", "recommended_reorder_point": 40, "lead_time_days": 4}
            ]
        },
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["updated_count"] == 1

    inv_resp = client.get("/inventory?store_id=1")
    sku1 = next(x for x in inv_resp.json()["items"] if x["sku_id"] == "SKU-1")
    assert sku1["reorder_point"] == 40
    assert sku1["lead_time_days"] == 4
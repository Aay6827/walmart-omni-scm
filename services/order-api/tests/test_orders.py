from fastapi.testclient import TestClient
from app.main import app, ORDERS

client = TestClient(app)


def test_health():
    ORDERS.clear()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["service"] == "order-api"


def test_list_orders_empty():
    ORDERS.clear()
    resp = client.get("/orders")
    assert resp.status_code == 200
    assert resp.json() == {"orders": []}


def test_metrics_endpoint():
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "omni_orders_created_total" in resp.text
from fastapi.testclient import TestClient
from app.main import app, ORDERS, get_pg_conn

client = TestClient(app)


def _clear_orders_state():
    ORDERS.clear()
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE orders")
            conn.commit()
    except Exception:
        pass


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_list_orders_empty():
    _clear_orders_state()
    resp = client.get("/orders")
    assert resp.status_code == 200
    assert resp.json() == {"orders": []}


def test_create_order_validation_error():
    resp = client.post("/orders", json={"store_id": 1, "items": []})
    assert resp.status_code == 422
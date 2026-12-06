from contextlib import asynccontextmanager
import json
import os
from uuid import uuid4
from typing import List
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
import httpx
import psycopg
import redis
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

INVENTORY_URL = os.getenv("INVENTORY_SCM_URL", "http://inventory-scm:8000")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://omni_user:omni_pass@postgres:5432/omni_scm")

ORDERS: dict[str, dict] = {}

ORDERS_CREATED = Counter("omni_orders_created_total", "Total confirmed orders", ["store_id"])
ORDER_FAILURES = Counter("omni_order_failures_total", "Total failed order attempts", ["store_id"])
ORDER_LATENCY = Histogram("omni_order_latency_seconds", "Order placement latency in seconds")


class OrderItem(BaseModel):
    sku_id: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class CreateOrderRequest(BaseModel):
    store_id: int = Field(..., gt=0)
    items: List[OrderItem] = Field(..., min_length=1)


def get_pg_conn():
    return psycopg.connect(DATABASE_URL, connect_timeout=3)


def init_db() -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS orders (
                        order_id TEXT PRIMARY KEY,
                        store_id INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        items_json TEXT NOT NULL
                    )
                    """
                )
            conn.commit()
    except Exception:
        pass


def save_order_pg(record: dict) -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO orders (order_id, store_id, status, items_json)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (order_id) DO UPDATE SET
                        store_id = EXCLUDED.store_id,
                        status = EXCLUDED.status,
                        items_json = EXCLUDED.items_json
                    """,
                    (record["order_id"], record["store_id"], record["status"], json.dumps(record["items"])),
                )
            conn.commit()
    except Exception:
        pass


def load_orders_pg() -> list[dict]:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT order_id, store_id, status, items_json FROM orders")
                rows = cur.fetchall()
                return [
                    {
                        "order_id": r[0],
                        "store_id": r[1],
                        "status": r[2],
                        "items": json.loads(r[3]),
                    }
                    for r in rows
                ]
    except Exception:
        return list(ORDERS.values())


def publish_event(channel: str, payload: str) -> None:
    try:
        client = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=1)
        client.publish(channel, payload)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    for row in load_orders_pg():
        ORDERS[row["order_id"]] = row
    yield


app = FastAPI(title="order-api", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "order-api"}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/orders")
def list_orders():
    persisted = load_orders_pg()
    if persisted:
        return {"orders": persisted}
    return {"orders": list(ORDERS.values())}


@app.post("/orders", status_code=201)
def create_order(req: CreateOrderRequest):
    order_id = f"ORD-{uuid4().hex[:8].upper()}"
    deducted_items = []

    with ORDER_LATENCY.time():
        with httpx.Client(timeout=5.0) as client:
            for item in req.items:
                resp = client.post(
                    f"{INVENTORY_URL}/inventory/deduct",
                    json={
                        "store_id": req.store_id,
                        "sku_id": item.sku_id,
                        "quantity": item.quantity,
                    },
                )
                if resp.status_code != 200:
                    ORDER_FAILURES.labels(store_id=str(req.store_id)).inc()
                    raise HTTPException(
                        status_code=400,
                        detail=f"Inventory deduction failed for {item.sku_id}: {resp.text}",
                    )
                deducted_items.append(resp.json())

    record = {
        "order_id": order_id,
        "store_id": req.store_id,
        "status": "CONFIRMED",
        "items": deducted_items,
    }
    ORDERS[order_id] = record
    save_order_pg(record)
    ORDERS_CREATED.labels(store_id=str(req.store_id)).inc()
    publish_event("orders.placed", f"{order_id}:store={req.store_id}")
    return record
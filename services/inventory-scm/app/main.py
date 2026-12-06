from contextlib import asynccontextmanager
import os
import random
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field
import psycopg
import redis
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://omni_user:omni_pass@postgres:5432/omni_scm")

STOCK: dict[tuple[int, str], dict] = {}
REPLENISH_ALERTS: list[dict] = []

STOCK_DEDUCTIONS = Counter("omni_stock_deductions_total", "Total inventory deductions", ["store_id", "sku_id"])
LOW_STOCK_ALERTS = Counter("omni_low_stock_alerts_total", "Total low-stock replenishment alerts", ["store_id"])
REORDER_SYNCS = Counter("omni_reorder_points_synced_total", "Total AI reorder point updates")


class SeedRequest(BaseModel):
    stores: int = Field(5, ge=1, le=50)
    skus: int = Field(25, ge=1, le=200)
    seed: int = Field(42)


class DeductRequest(BaseModel):
    store_id: int = Field(..., gt=0)
    sku_id: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class ReplenishRequest(BaseModel):
    store_id: int = Field(..., gt=0)
    sku_id: str = Field(..., min_length=1)
    add_quantity: int = Field(..., gt=0)


class ReorderRecommendationItem(BaseModel):
    store_id: int = Field(..., gt=0)
    sku_id: str = Field(..., min_length=1)
    recommended_reorder_point: int = Field(..., ge=1)
    lead_time_days: Optional[int] = Field(default=None, ge=1)


class ReorderPointsPayload(BaseModel):
    recommendations: List[ReorderRecommendationItem]


def get_pg_conn():
    return psycopg.connect(DATABASE_URL, connect_timeout=3)


def init_db() -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS inventory_stock (
                        store_id INTEGER NOT NULL,
                        sku_id TEXT NOT NULL,
                        on_hand INTEGER NOT NULL,
                        reorder_point INTEGER NOT NULL,
                        lead_time_days INTEGER NOT NULL,
                        replenishment_needed BOOLEAN NOT NULL,
                        PRIMARY KEY (store_id, sku_id)
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS replenishment_alerts (
                        id SERIAL PRIMARY KEY,
                        store_id INTEGER NOT NULL,
                        sku_id TEXT NOT NULL,
                        on_hand INTEGER NOT NULL,
                        reorder_point INTEGER NOT NULL,
                        suggested_order_qty INTEGER NOT NULL
                    )
                    """
                )
            conn.commit()
    except Exception:
        pass


def upsert_stock_pg(entry: dict) -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO inventory_stock (store_id, sku_id, on_hand, reorder_point, lead_time_days, replenishment_needed)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (store_id, sku_id) DO UPDATE SET
                        on_hand = EXCLUDED.on_hand,
                        reorder_point = EXCLUDED.reorder_point,
                        lead_time_days = EXCLUDED.lead_time_days,
                        replenishment_needed = EXCLUDED.replenishment_needed
                    """,
                    (
                        entry["store_id"],
                        entry["sku_id"],
                        entry["on_hand"],
                        entry["reorder_point"],
                        entry["lead_time_days"],
                        entry["replenishment_needed"],
                    ),
                )
            conn.commit()
    except Exception:
        pass


def save_alert_pg(alert: dict) -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO replenishment_alerts (store_id, sku_id, on_hand, reorder_point, suggested_order_qty)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        alert["store_id"],
                        alert["sku_id"],
                        alert["on_hand"],
                        alert["reorder_point"],
                        alert["suggested_order_qty"],
                    ),
                )
            conn.commit()
    except Exception:
        pass


def reset_pg_tables() -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE inventory_stock, replenishment_alerts RESTART IDENTITY")
            conn.commit()
    except Exception:
        pass


def load_state_pg() -> None:
    try:
        with get_pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT store_id, sku_id, on_hand, reorder_point, lead_time_days, replenishment_needed FROM inventory_stock"
                )
                for r in cur.fetchall():
                    STOCK[(r[0], r[1])] = {
                        "store_id": r[0],
                        "sku_id": r[1],
                        "on_hand": r[2],
                        "reorder_point": r[3],
                        "lead_time_days": r[4],
                        "replenishment_needed": bool(r[5]),
                    }
                cur.execute(
                    "SELECT store_id, sku_id, on_hand, reorder_point, suggested_order_qty FROM replenishment_alerts ORDER BY id ASC"
                )
                REPLENISH_ALERTS.clear()
                for r in cur.fetchall():
                    REPLENISH_ALERTS.append(
                        {
                            "store_id": r[0],
                            "sku_id": r[1],
                            "on_hand": r[2],
                            "reorder_point": r[3],
                            "suggested_order_qty": r[4],
                        }
                    )
    except Exception:
        pass


def publish_event(channel: str, message: str) -> None:
    try:
        client = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=1)
        client.publish(channel, message)
    except Exception:
        pass


def evaluate_stock(entry: dict) -> None:
    if entry["on_hand"] <= entry["reorder_point"] and not entry["replenishment_needed"]:
        entry["replenishment_needed"] = True
        alert = {
            "store_id": entry["store_id"],
            "sku_id": entry["sku_id"],
            "on_hand": entry["on_hand"],
            "reorder_point": entry["reorder_point"],
            "suggested_order_qty": max(entry["reorder_point"] * 2 - entry["on_hand"], 20),
        }
        REPLENISH_ALERTS.append(alert)
        save_alert_pg(alert)
        LOW_STOCK_ALERTS.labels(store_id=str(entry["store_id"])).inc()
        publish_event("scm.low_stock", f"store={entry['store_id']}:sku={entry['sku_id']}:on_hand={entry['on_hand']}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_state_pg()
    yield


app = FastAPI(title="inventory-scm", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "inventory-scm"}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/inventory/seed")
def seed_inventory(req: SeedRequest):
    rng = random.Random(req.seed)
    STOCK.clear()
    REPLENISH_ALERTS.clear()
    reset_pg_tables()

    for s in range(1, req.stores + 1):
        for k in range(1, req.skus + 1):
            sku = f"SKU-{k}"
            on_hand = rng.randint(25, 120)
            reorder_point = rng.randint(15, 35)
            record = {
                "store_id": s,
                "sku_id": sku,
                "on_hand": on_hand,
                "reorder_point": reorder_point,
                "lead_time_days": rng.randint(2, 7),
                "replenishment_needed": False,
            }
            STOCK[(s, sku)] = record
            upsert_stock_pg(record)

    return {"seeded_records": len(STOCK), "stores": req.stores, "skus": req.skus}


@app.get("/inventory")
def get_inventory(store_id: Optional[int] = Query(default=None)):
    items = [
        v for (s_id, _), v in STOCK.items()
        if store_id is None or s_id == store_id
    ]
    return {"count": len(items), "items": items}


@app.post("/inventory/deduct")
def deduct_inventory(req: DeductRequest):
    key = (req.store_id, req.sku_id)
    if key not in STOCK:
        STOCK[key] = {
            "store_id": req.store_id,
            "sku_id": req.sku_id,
            "on_hand": 50,
            "reorder_point": 15,
            "lead_time_days": 3,
            "replenishment_needed": False,
        }

    entry = STOCK[key]
    if entry["on_hand"] < req.quantity:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for store={req.store_id} sku={req.sku_id}: on_hand={entry['on_hand']}, requested={req.quantity}",
        )

    entry["on_hand"] -= req.quantity
    STOCK_DEDUCTIONS.labels(store_id=str(req.store_id), sku_id=req.sku_id).inc(req.quantity)
    evaluate_stock(entry)
    upsert_stock_pg(entry)
    return entry


@app.post("/inventory/replenish")
def replenish_inventory(req: ReplenishRequest):
    key = (req.store_id, req.sku_id)
    if key not in STOCK:
        raise HTTPException(status_code=404, detail="Store/SKU record not found")

    entry = STOCK[key]
    entry["on_hand"] += req.add_quantity
    if entry["on_hand"] > entry["reorder_point"]:
        entry["replenishment_needed"] = False
    upsert_stock_pg(entry)
    return entry


@app.post("/inventory/reorder-points")
def sync_reorder_points(payload: ReorderPointsPayload):
    updated = 0
    for rec in payload.recommendations:
        key = (rec.store_id, rec.sku_id)
        if key in STOCK:
            STOCK[key]["reorder_point"] = rec.recommended_reorder_point
            if rec.lead_time_days is not None:
                STOCK[key]["lead_time_days"] = rec.lead_time_days
            evaluate_stock(STOCK[key])
            upsert_stock_pg(STOCK[key])
            updated += 1

    REORDER_SYNCS.inc(updated)
    return {"updated_count": updated}


@app.get("/inventory/replenishment-alerts")
def replenishment_alerts(store_id: Optional[int] = Query(default=None)):
    if store_id is None:
        return REPLENISH_ALERTS
    return [a for a in REPLENISH_ALERTS if a["store_id"] == store_id]
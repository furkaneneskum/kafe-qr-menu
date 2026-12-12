"""Müşteri tarafı: giriş gerektirmez, masa QR token'ı ile çalışır."""

import sqlite3

from fastapi import APIRouter, Depends, status

from app.api.deps import get_db, get_settings
from app.config import Settings
from app.database import utc_now
from app.models import OrderIn, ServiceRequestIn
from app.services import menu, orders, service_requests, tables

router = APIRouter(prefix="/api/public/tables/{token}", tags=["Müşteri"])


def _public_order(order: dict) -> dict:
    # Müşteriye iç kimlikleri (table_id gibi) göstermeye gerek yok.
    return {k: order[k] for k in ("id", "status", "note", "total_cents", "created_at", "items")}


@router.get("/menu")
def get_menu(token: str, conn: sqlite3.Connection = Depends(get_db),
             settings: Settings = Depends(get_settings)):
    table = tables.get_table_by_token(conn, token)
    return {
        "cafe": {"name": settings.cafe_name},
        "table": {"name": table["name"]},
        "categories": menu.get_public_menu(conn),
    }


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def place_order(token: str, body: OrderIn, conn: sqlite3.Connection = Depends(get_db)):
    table = tables.get_table_by_token(conn, token)
    # Sipariş ve satırları tek işlemde (transaction) kaydedilir: ya hepsi ya hiçbiri.
    with conn:
        order = orders.create_order(
            conn,
            table["id"],
            [line.model_dump() for line in body.items],
            note=body.note,
            now=utc_now(),
        )
    return _public_order(order)


@router.get("/orders/{order_id}")
def get_order(token: str, order_id: int, conn: sqlite3.Connection = Depends(get_db)):
    table = tables.get_table_by_token(conn, token)
    return _public_order(orders.get_order_for_table(conn, order_id, table["id"]))


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def call_staff(token: str, body: ServiceRequestIn, conn: sqlite3.Connection = Depends(get_db)):
    table = tables.get_table_by_token(conn, token)
    with conn:
        req = service_requests.create_request(conn, table["id"], body.kind, utc_now())
    return {"id": req["id"], "kind": req["kind"], "status": req["status"]}

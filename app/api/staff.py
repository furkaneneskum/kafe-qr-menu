"""Personel (mutfak, garson) tarafı: giriş gerekir, admin de kullanabilir."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_db
from app.database import utc_now
from app.errors import BusinessRuleError
from app.models import StatusUpdate
from app.services import orders, service_requests

router = APIRouter(prefix="/api", tags=["Personel"], dependencies=[Depends(get_current_user)])


@router.get("/orders")
def list_orders(
    status: list[str] = Query(default=list(orders.ACTIVE_STATUSES)),
    conn: sqlite3.Connection = Depends(get_db),
):
    unknown = set(status) - set(orders.ALLOWED_TRANSITIONS)
    if unknown:
        raise BusinessRuleError(f"Geçersiz durum: {', '.join(sorted(unknown))}")
    return orders.list_orders(conn, tuple(status))


@router.get("/orders/{order_id}")
def get_order(order_id: int, conn: sqlite3.Connection = Depends(get_db)):
    return orders.get_order(conn, order_id)


@router.patch("/orders/{order_id}/status")
def change_status(order_id: int, body: StatusUpdate, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        return orders.change_status(conn, order_id, body.status, utc_now())


@router.get("/requests")
def list_requests(conn: sqlite3.Connection = Depends(get_db)):
    return service_requests.list_open_requests(conn)


@router.post("/requests/{request_id}/resolve")
def resolve_request(request_id: int, conn: sqlite3.Connection = Depends(get_db)):
    with conn:
        return service_requests.resolve_request(conn, request_id, utc_now())

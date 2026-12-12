"""Garson çağırma ve hesap isteme."""

import sqlite3
from datetime import datetime

from app.database import to_db_time
from app.errors import BusinessRuleError, NotFoundError

KINDS = ("waiter", "bill")


def _request(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "table_id": row["table_id"],
        "table_name": row["table_name"],
        "kind": row["kind"],
        "status": row["status"],
        "created_at": row["created_at"],
        "resolved_at": row["resolved_at"],
    }


_SELECT = """
    SELECT r.*, t.name AS table_name
      FROM service_requests r
      JOIN cafe_tables t ON t.id = r.table_id
"""


def get_request(conn: sqlite3.Connection, request_id: int) -> dict:
    row = conn.execute(_SELECT + " WHERE r.id = ?", (request_id,)).fetchone()
    if row is None:
        raise NotFoundError("Çağrı bulunamadı.")
    return _request(row)


def create_request(conn: sqlite3.Connection, table_id: int, kind: str, now: datetime) -> dict:
    if kind not in KINDS:
        raise BusinessRuleError(f"Geçersiz çağrı türü: {kind}")
    # Müşteri butona 5 kez basarsa 5 ayrı çağrı oluşmasın: aynı türde açık
    # bir çağrı varsa onu döneriz. Buna "idempotent" davranış denir.
    existing = conn.execute(
        "SELECT id FROM service_requests WHERE table_id = ? AND kind = ? AND status = 'open'",
        (table_id, kind),
    ).fetchone()
    if existing:
        return get_request(conn, existing["id"])
    cur = conn.execute(
        "INSERT INTO service_requests (table_id, kind, created_at) VALUES (?, ?, ?)",
        (table_id, kind, to_db_time(now)),
    )
    return get_request(conn, cur.lastrowid)


def list_open_requests(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(_SELECT + " WHERE r.status = 'open' ORDER BY r.created_at, r.id").fetchall()
    return [_request(r) for r in rows]


def resolve_request(conn: sqlite3.Connection, request_id: int, now: datetime) -> dict:
    req = get_request(conn, request_id)
    if req["status"] == "open":
        conn.execute(
            "UPDATE service_requests SET status = 'done', resolved_at = ? WHERE id = ?",
            (to_db_time(now), request_id),
        )
    return get_request(conn, request_id)

import sqlite3
from datetime import datetime

from app.database import to_db_time
from app.errors import BusinessRuleError, NotFoundError

# Siparişin yaşam döngüsü. Bir durumdan sadece listelenen durumlara geçilebilir.
# Bu yapıya "durum makinesi" (state machine) denir: kuralları tek bir yerde
# toplar, "servis edilmiş siparişi tekrar hazırlanıyor yapmak" gibi hataları engeller.
#
#   received -> preparing -> ready -> served -> paid
#        \           \
#         +-----------+----> cancelled
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "received": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"served"},
    "served": {"paid"},
    "paid": set(),
    "cancelled": set(),
}

ACTIVE_STATUSES = ("received", "preparing", "ready")

MAX_LINES = 30
MAX_QUANTITY = 20


def _order_items(conn: sqlite3.Connection, order_ids: list[int]) -> dict[int, list[dict]]:
    """Birden çok siparişin satırlarını TEK sorguda getirir."""
    result: dict[int, list[dict]] = {oid: [] for oid in order_ids}
    if not order_ids:
        return result
    placeholders = ",".join("?" for _ in order_ids)  # "?,?,?" -> SQL injection'a karşı güvenli
    rows = conn.execute(
        f"SELECT * FROM order_items WHERE order_id IN ({placeholders}) ORDER BY id",
        order_ids,
    ).fetchall()
    for r in rows:
        result[r["order_id"]].append({
            "menu_item_id": r["menu_item_id"],
            "name": r["item_name"],
            "unit_price_cents": r["unit_price_cents"],
            "quantity": r["quantity"],
            "note": r["note"],
            "line_total_cents": r["unit_price_cents"] * r["quantity"],
        })
    return result


def _order(row: sqlite3.Row, items: list[dict]) -> dict:
    return {
        "id": row["id"],
        "table_id": row["table_id"],
        "table_name": row["table_name"],
        "status": row["status"],
        "note": row["note"],
        "total_cents": row["total_cents"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "items": items,
    }


_ORDER_SELECT = """
    SELECT o.*, t.name AS table_name
      FROM orders o
      JOIN cafe_tables t ON t.id = o.table_id
"""


def get_order(conn: sqlite3.Connection, order_id: int) -> dict:
    row = conn.execute(_ORDER_SELECT + " WHERE o.id = ?", (order_id,)).fetchone()
    if row is None:
        raise NotFoundError("Sipariş bulunamadı.")
    return _order(row, _order_items(conn, [order_id])[order_id])


def get_order_for_table(conn: sqlite3.Connection, order_id: int, table_id: int) -> dict:
    """Müşteri sadece KENDİ masasının siparişini görebilir."""
    order = get_order(conn, order_id)
    if order["table_id"] != table_id:
        # "Var ama senin değil" demek yerine "yok" deriz: bilgi sızdırmayız.
        raise NotFoundError("Sipariş bulunamadı.")
    return order


def list_orders(conn: sqlite3.Connection, statuses: tuple[str, ...] = ACTIVE_STATUSES,
                limit: int = 200) -> list[dict]:
    placeholders = ",".join("?" for _ in statuses)
    rows = conn.execute(
        _ORDER_SELECT + f" WHERE o.status IN ({placeholders}) ORDER BY o.created_at, o.id LIMIT ?",
        (*statuses, limit),
    ).fetchall()
    items = _order_items(conn, [r["id"] for r in rows])
    return [_order(r, items[r["id"]]) for r in rows]


def create_order(conn: sqlite3.Connection, table_id: int, lines: list[dict], note: str,
                 now: datetime) -> dict:
    """Yeni sipariş oluşturur.

    lines: [{"menu_item_id": 3, "quantity": 2, "note": "şekersiz"}, ...]

    En önemli kural: FİYATI İSTEMCİDEN ALMAYIZ. Müşterinin tarayıcısı istediği
    fiyatı gönderebilir; doğru fiyat her zaman veritabanından okunur.
    """
    if not lines:
        raise BusinessRuleError("Sipariş en az bir ürün içermeli.")
    if len(lines) > MAX_LINES:
        raise BusinessRuleError(f"Bir siparişte en fazla {MAX_LINES} satır olabilir.")
    for line in lines:
        if not 1 <= line["quantity"] <= MAX_QUANTITY:
            raise BusinessRuleError(f"Adet 1 ile {MAX_QUANTITY} arasında olmalı.")

    ids = sorted({line["menu_item_id"] for line in lines})
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT id, name, price_cents, is_available FROM menu_items WHERE id IN ({placeholders})",
        ids,
    ).fetchall()
    menu = {r["id"]: r for r in rows}

    for item_id in ids:
        if item_id not in menu:
            raise BusinessRuleError(f"Menüde olmayan ürün: #{item_id}")
        if not menu[item_id]["is_available"]:
            raise BusinessRuleError(f"'{menu[item_id]['name']}' şu an tükendi.")

    total = sum(menu[l["menu_item_id"]]["price_cents"] * l["quantity"] for l in lines)
    ts = to_db_time(now)

    cur = conn.execute(
        """INSERT INTO orders (table_id, status, note, total_cents, created_at, updated_at)
           VALUES (?, 'received', ?, ?, ?, ?)""",
        (table_id, note.strip(), total, ts, ts),
    )
    order_id = cur.lastrowid
    conn.executemany(
        """INSERT INTO order_items
               (order_id, menu_item_id, item_name, unit_price_cents, quantity, note)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [
            (order_id, l["menu_item_id"], menu[l["menu_item_id"]]["name"],
             menu[l["menu_item_id"]]["price_cents"], l["quantity"], l.get("note", "").strip())
            for l in lines
        ],
    )
    # Commit burada yapılmaz: API katmanı istek başarıyla bitince commit eder.
    # Bir hata olursa sipariş ve satırları BİRLİKTE geri alınır (atomiklik).
    return get_order(conn, order_id)


def change_status(conn: sqlite3.Connection, order_id: int, new_status: str,
                  now: datetime) -> dict:
    order = get_order(conn, order_id)
    if new_status not in ALLOWED_TRANSITIONS:
        raise BusinessRuleError(f"Geçersiz durum: {new_status}")
    if new_status not in ALLOWED_TRANSITIONS[order["status"]]:
        raise BusinessRuleError(
            f"Sipariş '{order['status']}' durumundan '{new_status}' durumuna geçemez."
        )
    conn.execute(
        "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, to_db_time(now), order_id),
    )
    return get_order(conn, order_id)


def list_orders_between(conn: sqlite3.Connection, start: str, end: str,
                        status: str | None = None) -> list[dict]:
    """Belirli bir zaman aralığındaki siparişler (en yeni en üstte). Sipariş geçmişi için."""
    sql = _ORDER_SELECT + " WHERE o.created_at >= ? AND o.created_at < ?"
    params: list = [start, end]
    if status:
        sql += " AND o.status = ?"
        params.append(status)
    rows = conn.execute(sql + " ORDER BY o.created_at DESC, o.id DESC", params).fetchall()
    items = _order_items(conn, [r["id"] for r in rows])
    return [_order(r, items[r["id"]]) for r in rows]

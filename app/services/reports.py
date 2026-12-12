"""Günlük satış raporu.

Zamanlar veritabanında UTC saklanır, ama kafe sahibi "bugün" derken Kıbrıs
saatini kastediyor. Bu yüzden yerel günün başlangıcını ve bitişini UTC'ye
çevirip o aralıkta sorgu yapıyoruz.
"""

import sqlite3
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.database import from_db_time, to_db_time


def local_day_range_utc(day: date, tz_name: str) -> tuple[str, str]:
    tz = ZoneInfo(tz_name)
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = start + timedelta(days=1)
    return to_db_time(start), to_db_time(end)


def today_local(tz_name: str) -> date:
    """Kafenin bulunduğu yerdeki bugünün tarihi."""
    return datetime.now(ZoneInfo(tz_name)).date()


def daily_summary(conn: sqlite3.Connection, day: date, tz_name: str) -> dict:
    start, end = local_day_range_utc(day, tz_name)
    tz = ZoneInfo(tz_name)

    orders = conn.execute(
        "SELECT id, status, total_cents, created_at FROM orders "
        "WHERE created_at >= ? AND created_at < ?",
        (start, end),
    ).fetchall()

    valid = [o for o in orders if o["status"] != "cancelled"]
    revenue = sum(o["total_cents"] for o in valid)
    paid = sum(o["total_cents"] for o in valid if o["status"] == "paid")

    # Saatlik dağılım: siparişleri yerel saate göre grupla.
    hourly: dict[int, dict] = {}
    for o in valid:
        hour = from_db_time(o["created_at"]).astimezone(tz).hour
        slot = hourly.setdefault(hour, {"hour": hour, "order_count": 0, "revenue_cents": 0})
        slot["order_count"] += 1
        slot["revenue_cents"] += o["total_cents"]

    # En çok satan ürünler: gruplama işini SQL'e yaptırıyoruz (GROUP BY).
    top = conn.execute(
        """SELECT oi.item_name AS name,
                  SUM(oi.quantity) AS quantity,
                  SUM(oi.quantity * oi.unit_price_cents) AS revenue_cents
             FROM order_items oi
             JOIN orders o ON o.id = oi.order_id
            WHERE o.created_at >= ? AND o.created_at < ? AND o.status != 'cancelled'
            GROUP BY oi.item_name
            ORDER BY quantity DESC, revenue_cents DESC
            LIMIT 5""",
        (start, end),
    ).fetchall()

    return {
        "date": day.isoformat(),
        "order_count": len(valid),
        "cancelled_count": len(orders) - len(valid),
        "revenue_cents": revenue,
        "paid_cents": paid,
        # Tam sayı bölmesi (//): kuruş cinsinden ortalama, ondalık yok.
        "average_order_cents": revenue // len(valid) if valid else 0,
        "top_items": [dict(r) for r in top],
        "hourly": [hourly[h] for h in sorted(hourly)],
    }

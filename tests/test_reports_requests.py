from datetime import date, datetime, timezone

from app.services import orders, reports, service_requests

TZ = "Europe/Nicosia"  # Aralık ayında UTC+2


def _order(conn, sample, when, item="latte", qty=1):
    return orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample[item]["id"], "quantity": qty}],
        note="", now=when,
    )


def test_local_day_range():
    start, end = reports.local_day_range_utc(date(2026, 12, 12), TZ)
    assert start == "2026-12-11T22:00:00+00:00"
    assert end == "2026-12-12T22:00:00+00:00"


def test_daily_summary(conn, sample):
    morning = datetime(2026, 12, 12, 7, 30, tzinfo=timezone.utc)   # yerel 09:30
    noon = datetime(2026, 12, 12, 10, 15, tzinfo=timezone.utc)     # yerel 12:15
    _order(conn, sample, morning, "latte", 2)                       # 24000
    paid = _order(conn, sample, noon, "tea", 1)                     # 3000
    for s in ("preparing", "ready", "served", "paid"):
        orders.change_status(conn, paid["id"], s, noon)
    cancelled = _order(conn, sample, noon, "cake", 3)
    orders.change_status(conn, cancelled["id"], "cancelled", noon)

    # Yerel saatle ertesi güne düşen sipariş (UTC 22:30 = yerel 00:30) sayılmamalı.
    _order(conn, sample, datetime(2026, 12, 12, 22, 30, tzinfo=timezone.utc))

    s = reports.daily_summary(conn, date(2026, 12, 12), TZ)
    assert s["order_count"] == 2
    assert s["cancelled_count"] == 1
    assert s["revenue_cents"] == 27000
    assert s["paid_cents"] == 3000
    assert s["average_order_cents"] == 13500
    assert s["top_items"][0] == {"name": "Latte", "quantity": 2, "revenue_cents": 24000}
    assert [h["hour"] for h in s["hourly"]] == [9, 12]


def test_empty_day(conn, sample):
    s = reports.daily_summary(conn, date(2026, 1, 1), TZ)
    assert s["order_count"] == 0 and s["average_order_cents"] == 0


def test_service_request_is_idempotent(conn, sample, now):
    a = service_requests.create_request(conn, sample["t1"]["id"], "waiter", now)
    b = service_requests.create_request(conn, sample["t1"]["id"], "waiter", now)
    assert a["id"] == b["id"]
    c = service_requests.create_request(conn, sample["t1"]["id"], "bill", now)
    assert c["id"] != a["id"]
    assert len(service_requests.list_open_requests(conn)) == 2

    service_requests.resolve_request(conn, a["id"], now)
    assert len(service_requests.list_open_requests(conn)) == 1
    # Çözüldükten sonra yeni çağrı açılabilir.
    d = service_requests.create_request(conn, sample["t1"]["id"], "waiter", now)
    assert d["id"] != a["id"]

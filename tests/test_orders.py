import pytest

from app.errors import BusinessRuleError, NotFoundError
from app.services import menu, orders


def test_total_is_calculated_from_database_prices(conn, sample, now):
    order = orders.create_order(
        conn, sample["t1"]["id"],
        [{"menu_item_id": sample["latte"]["id"], "quantity": 2},
         {"menu_item_id": sample["cake"]["id"], "quantity": 1, "note": "çatal 2 tane"}],
        note="", now=now,
    )
    assert order["status"] == "received"
    assert order["total_cents"] == 2 * 12000 + 15000
    assert order["items"][1]["note"] == "çatal 2 tane"
    assert order["table_name"] == "Masa 1"


def test_client_cannot_send_its_own_price(conn, sample, now):
    # İstemci fiyat gönderse bile dikkate alınmaz.
    order = orders.create_order(
        conn, sample["t1"]["id"],
        [{"menu_item_id": sample["latte"]["id"], "quantity": 1, "price_cents": 1}],
        note="", now=now,
    )
    assert order["total_cents"] == 12000


def test_price_change_does_not_affect_old_orders(conn, sample, now):
    order = orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample["tea"]["id"], "quantity": 1}],
        note="", now=now,
    )
    menu.update_item(conn, sample["tea"]["id"], price_cents=5000)
    again = orders.get_order(conn, order["id"])
    assert again["total_cents"] == 3000
    assert again["items"][0]["unit_price_cents"] == 3000


def test_deleted_menu_item_keeps_order_history(conn, sample, now):
    order = orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample["tea"]["id"], "quantity": 1}],
        note="", now=now,
    )
    menu.delete_item(conn, sample["tea"]["id"])
    again = orders.get_order(conn, order["id"])
    assert again["items"][0]["name"] == "Çay"
    assert again["items"][0]["menu_item_id"] is None


@pytest.mark.parametrize("lines, message", [
    ([], "en az bir"),
    ([{"menu_item_id": 999, "quantity": 1}], "Menüde olmayan"),
    ([{"menu_item_id": 1, "quantity": 0}], "Adet"),
    ([{"menu_item_id": 1, "quantity": 21}], "Adet"),
])
def test_invalid_orders_are_rejected(conn, sample, now, lines, message):
    with pytest.raises(BusinessRuleError, match=message):
        orders.create_order(conn, sample["t1"]["id"], lines, note="", now=now)


def test_unavailable_item_cannot_be_ordered(conn, sample, now):
    menu.update_item(conn, sample["cake"]["id"], is_available=False)
    with pytest.raises(BusinessRuleError, match="tükendi"):
        orders.create_order(
            conn, sample["t1"]["id"], [{"menu_item_id": sample["cake"]["id"], "quantity": 1}],
            note="", now=now,
        )


def test_status_flow(conn, sample, now):
    order = orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample["tea"]["id"], "quantity": 1}],
        note="", now=now,
    )
    for status in ("preparing", "ready", "served", "paid"):
        order = orders.change_status(conn, order["id"], status, now)
    assert order["status"] == "paid"


@pytest.mark.parametrize("path, bad", [
    ((), "ready"),                     # received -> ready atlanamaz
    (("preparing", "ready"), "cancelled"),  # hazır sipariş iptal edilemez
    (("cancelled",), "preparing"),     # iptal edilen geri gelmez
    ((), "uçuyor"),                    # olmayan durum
])
def test_invalid_status_changes(conn, sample, now, path, bad):
    order = orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample["tea"]["id"], "quantity": 1}],
        note="", now=now,
    )
    for status in path:
        orders.change_status(conn, order["id"], status, now)
    with pytest.raises(BusinessRuleError):
        orders.change_status(conn, order["id"], bad, now)


def test_customer_cannot_see_other_tables_order(conn, sample, now):
    order = orders.create_order(
        conn, sample["t1"]["id"], [{"menu_item_id": sample["tea"]["id"], "quantity": 1}],
        note="", now=now,
    )
    assert orders.get_order_for_table(conn, order["id"], sample["t1"]["id"])["id"] == order["id"]
    with pytest.raises(NotFoundError):
        orders.get_order_for_table(conn, order["id"], sample["t2"]["id"])


def test_list_orders_returns_only_active(conn, sample, now):
    line = [{"menu_item_id": sample["tea"]["id"], "quantity": 1}]
    a = orders.create_order(conn, sample["t1"]["id"], line, note="", now=now)
    b = orders.create_order(conn, sample["t2"]["id"], line, note="", now=now)
    orders.change_status(conn, b["id"], "cancelled", now)
    active = orders.list_orders(conn)
    assert [o["id"] for o in active] == [a["id"]]
    assert active[0]["items"][0]["name"] == "Çay"

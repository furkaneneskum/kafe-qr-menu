import pytest

from app.errors import BusinessRuleError, ConflictError, NotFoundError
from app.services import menu, tables


def test_public_menu_hides_unavailable_items_and_empty_categories(conn, sample):
    menu.update_item(conn, sample["cake"]["id"], is_available=False)
    public = menu.get_public_menu(conn)
    assert [c["name"] for c in public] == ["İçecekler"]
    assert [i["name"] for i in public[0]["items"]] == ["Latte", "Çay"]


def test_category_with_items_cannot_be_deleted(conn, sample):
    with pytest.raises(ConflictError):
        menu.delete_category(conn, sample["drinks"]["id"])


def test_duplicate_category_name(conn, sample):
    with pytest.raises(ConflictError):
        menu.create_category(conn, "Tatlılar")


def test_partial_item_update_keeps_other_fields(conn, sample):
    updated = menu.update_item(conn, sample["latte"]["id"], price_cents=13000)
    assert updated["price_cents"] == 13000
    assert updated["name"] == "Latte"


def test_item_validation(conn, sample):
    with pytest.raises(BusinessRuleError):
        menu.update_item(conn, sample["latte"]["id"], price_cents=-5)
    with pytest.raises(BusinessRuleError):
        menu.update_item(conn, sample["latte"]["id"], hacked=True)
    with pytest.raises(NotFoundError):
        menu.create_item(conn, 999, "Hayalet", 100)


def test_table_tokens_are_unique_and_random(conn, sample):
    assert sample["t1"]["qr_token"] != sample["t2"]["qr_token"]
    assert len(sample["t1"]["qr_token"]) >= 16


def test_inactive_table_token_is_not_found(conn, sample):
    token = sample["t1"]["qr_token"]
    assert tables.get_table_by_token(conn, token)["name"] == "Masa 1"
    tables.update_table(conn, sample["t1"]["id"], is_active=False)
    with pytest.raises(NotFoundError):
        tables.get_table_by_token(conn, token)


def test_regenerated_token_invalidates_old_one(conn, sample):
    old = sample["t1"]["qr_token"]
    new = tables.regenerate_token(conn, sample["t1"]["id"])["qr_token"]
    assert new != old
    with pytest.raises(NotFoundError):
        tables.get_table_by_token(conn, old)

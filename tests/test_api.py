"""Uçtan uca API testleri.

Servis testlerinden farkı: burada gerçek HTTP istekleri (TestClient ile) atılır;
doğrulama, giriş kontrolü, yetki ve hata kodları da test edilir.
"""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.database import connect  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import menu, tables, users  # noqa: E402
from tests.conftest import FAST_ITERATIONS  # noqa: E402


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        cafe_name="Test Kafe",
        db_path=str(tmp_path / "test.db"),
        secret_key="test-anahtari-en-az-otuz-iki-bayt-uzunlukta",
        token_minutes=5,
        timezone="Europe/Nicosia",
        public_base_url="http://test",
        password_iterations=FAST_ITERATIONS,
        upload_dir=str(tmp_path / "uploads"),
    )
    app = create_app(settings)
    with TestClient(app) as c:  # "with" lifespan'i (tablo oluşturma) çalıştırır
        conn = connect(settings.db_path)
        users.create_user(conn, "admin", "admin12345", "admin", FAST_ITERATIONS)
        users.create_user(conn, "mutfak", "mutfak12345", "staff", FAST_ITERATIONS)
        cat = menu.create_category(conn, "İçecekler")
        item = menu.create_item(conn, cat["id"], "Latte", 12000)
        table = tables.create_table(conn, "Masa 1")
        conn.commit()
        conn.close()
        c.item_id = item["id"]
        c.category_id = cat["id"]
        c.table_id = table["id"]
        c.token = table["qr_token"]
        c.upload_dir = tmp_path / "uploads"
        yield c


def login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def place_order(client, quantity=1, token=None):
    return client.post(f"/api/public/tables/{token or client.token}/orders",
                       json={"items": [{"menu_item_id": client.item_id, "quantity": quantity}]})


# --- Müşteri ---------------------------------------------------------------------

def test_full_order_flow(client):
    menu_resp = client.get(f"/api/public/tables/{client.token}/menu")
    assert menu_resp.status_code == 200
    body = menu_resp.json()
    assert body["cafe"]["name"] == "Test Kafe"
    assert body["table"]["name"] == "Masa 1"

    r = client.post(f"/api/public/tables/{client.token}/orders",
                    json={"items": [{"menu_item_id": client.item_id, "quantity": 2, "note": "şekersiz"}],
                          "note": "acele yok"})
    assert r.status_code == 201
    order_id = r.json()["id"]
    assert r.json()["total_cents"] == 24000
    assert r.json()["items"][0]["note"] == "şekersiz"
    assert "table_id" not in r.json()  # iç bilgiler müşteriye gösterilmez

    staff = login(client, "mutfak", "mutfak12345")
    assert [o["id"] for o in client.get("/api/orders", headers=staff).json()] == [order_id]

    for step in ("preparing", "ready", "served", "paid"):
        r = client.patch(f"/api/orders/{order_id}/status", json={"status": step}, headers=staff)
        assert r.status_code == 200, r.text

    status = client.get(f"/api/public/tables/{client.token}/orders/{order_id}").json()["status"]
    assert status == "paid"
    # Ödenen sipariş artık aktif listede değil
    assert client.get("/api/orders", headers=staff).json() == []
    paid = client.get("/api/orders?status=paid", headers=staff).json()
    assert [o["id"] for o in paid] == [order_id]


def test_order_is_saved_before_response(client):
    """Cevap geldiği anda sipariş veritabanında olmalı (commit cevaptan önce)."""
    order_id = place_order(client).json()["id"]
    r = client.get(f"/api/public/tables/{client.token}/orders/{order_id}")
    assert r.status_code == 200


def test_failed_order_leaves_nothing_behind(client):
    r = client.post(f"/api/public/tables/{client.token}/orders",
                    json={"items": [{"menu_item_id": client.item_id, "quantity": 1},
                                    {"menu_item_id": 999, "quantity": 1}]})
    assert r.status_code == 400
    admin = login(client, "admin", "admin12345")
    assert client.get("/api/admin/orders", headers=admin).json() == []


def test_wrong_or_inactive_table_token_is_404(client):
    assert client.get("/api/public/tables/yanlis/menu").status_code == 404
    admin = login(client, "admin", "admin12345")
    client.patch(f"/api/admin/tables/{client.table_id}", json={"is_active": False}, headers=admin)
    assert client.get(f"/api/public/tables/{client.token}/menu").status_code == 404
    assert place_order(client).status_code == 404


def test_customer_cannot_read_other_tables_order(client):
    admin = login(client, "admin", "admin12345")
    other = client.post("/api/admin/tables", json={"name": "Masa 2"}, headers=admin).json()
    order_id = place_order(client).json()["id"]
    r = client.get(f"/api/public/tables/{other['qr_token']}/orders/{order_id}")
    assert r.status_code == 404


def test_validation_errors_are_422(client):
    base = f"/api/public/tables/{client.token}/orders"
    assert client.post(base, json={"items": [{"menu_item_id": client.item_id, "quantity": "iki"}]}).status_code == 422
    assert client.post(base, json={"items": []}).status_code == 422
    assert client.post(base, json={"items": [{"menu_item_id": client.item_id, "quantity": 50}]}).status_code == 422
    assert client.post(f"/api/public/tables/{client.token}/requests", json={"kind": "dans"}).status_code == 422


def test_service_requests(client):
    base = f"/api/public/tables/{client.token}/requests"
    first = client.post(base, json={"kind": "waiter"}).json()
    again = client.post(base, json={"kind": "waiter"}).json()
    assert first["id"] == again["id"]  # aynı çağrı tekrar açılmaz
    client.post(base, json={"kind": "bill"})

    staff = login(client, "mutfak", "mutfak12345")
    open_requests = client.get("/api/requests", headers=staff).json()
    assert {r["kind"] for r in open_requests} == {"waiter", "bill"}
    r = client.post(f"/api/requests/{first['id']}/resolve", headers=staff)
    assert r.json()["status"] == "done"
    assert len(client.get("/api/requests", headers=staff).json()) == 1


# --- Personel ---------------------------------------------------------------------

def test_business_rule_errors_are_400(client):
    staff = login(client, "mutfak", "mutfak12345")
    order_id = place_order(client).json()["id"]
    r = client.patch(f"/api/orders/{order_id}/status", json={"status": "served"}, headers=staff)
    assert r.status_code == 400
    assert "geçemez" in r.json()["detail"]
    assert client.get("/api/orders?status=uçuyor", headers=staff).status_code == 400
    assert client.patch("/api/orders/999/status", json={"status": "ready"}, headers=staff).status_code == 404


def test_auth_rules(client):
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/orders", headers={"Authorization": "Bearer sahte"}).status_code == 401
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "yanlis"})
    assert bad.status_code == 401
    nobody = client.post("/api/auth/login", json={"username": "yok", "password": "yanlis"})
    assert nobody.json()["detail"] == bad.json()["detail"]  # aynı mesaj, bilgi sızmaz

    staff = login(client, "mutfak", "mutfak12345")
    assert client.get("/api/auth/me", headers=staff).json()["role"] == "staff"
    assert client.get("/api/admin/items", headers=staff).status_code == 403
    admin = login(client, "admin", "admin12345")
    assert client.get("/api/admin/items", headers=admin).status_code == 200


def test_deactivated_user_token_stops_working(client):
    staff = login(client, "mutfak", "mutfak12345")
    admin = login(client, "admin", "admin12345")
    staff_id = client.get("/api/auth/me", headers=staff).json()["id"]
    client.patch(f"/api/admin/users/{staff_id}", json={"is_active": False}, headers=admin)
    assert client.get("/api/orders", headers=staff).status_code == 401


# --- Yönetim -----------------------------------------------------------------------

def test_admin_menu_management(client):
    admin = login(client, "admin", "admin12345")
    cat = client.post("/api/admin/categories", json={"name": "Tatlılar", "sort_order": 2},
                      headers=admin).json()
    assert client.post("/api/admin/categories", json={"name": "Tatlılar"},
                       headers=admin).status_code == 409

    item = client.post("/api/admin/items", headers=admin, json={
        "category_id": cat["id"], "name": "Sufle", "price_cents": 16000}).json()
    r = client.patch(f"/api/admin/items/{item['id']}", json={"price_cents": 17000}, headers=admin)
    assert r.json()["price_cents"] == 17000 and r.json()["name"] == "Sufle"

    # Ürün varken kategori silinemez, ürün silinince silinebilir
    assert client.delete(f"/api/admin/categories/{cat['id']}", headers=admin).status_code == 409
    assert client.delete(f"/api/admin/items/{item['id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/admin/categories/{cat['id']}", headers=admin).status_code == 204

    r = client.patch(f"/api/admin/categories/{client.category_id}", json={"name": "Sıcaklar"},
                     headers=admin)
    assert r.json()["name"] == "Sıcaklar"


def test_sold_out_item_disappears_from_menu(client):
    admin = login(client, "admin", "admin12345")
    client.patch(f"/api/admin/items/{client.item_id}", json={"is_available": False}, headers=admin)
    assert client.get(f"/api/public/tables/{client.token}/menu").json()["categories"] == []
    r = place_order(client)
    assert r.status_code == 400 and "tükendi" in r.json()["detail"]


def test_admin_tables_and_qr(client):
    admin = login(client, "admin", "admin12345")
    t = client.post("/api/admin/tables", json={"name": "Bahçe 1"}, headers=admin).json()
    assert t["menu_url"] == f"http://test/menu.html?t={t['qr_token']}"
    assert t["qr_svg"].startswith("<svg")
    new = client.post(f"/api/admin/tables/{t['id']}/regenerate-token", headers=admin).json()
    assert new["qr_token"] != t["qr_token"]
    assert client.get(f"/api/public/tables/{t['qr_token']}/menu").status_code == 404
    assert client.get(f"/api/public/tables/{new['qr_token']}/menu").status_code == 200
    assert client.post("/api/admin/tables", json={"name": "Bahçe 1"}, headers=admin).status_code == 409


def test_admin_users(client):
    admin = login(client, "admin", "admin12345")
    u = client.post("/api/admin/users", headers=admin,
                    json={"username": "garson1", "password": "garson1234", "role": "staff"})
    assert u.status_code == 201
    assert client.post("/api/admin/users", headers=admin,
                       json={"username": "kisa", "password": "123"}).status_code == 422

    # Parola sıfırlama: eski parola çalışmaz, yenisi çalışır
    client.patch(f"/api/admin/users/{u.json()['id']}", json={"password": "yeniparola1"}, headers=admin)
    assert client.post("/api/auth/login",
                       json={"username": "garson1", "password": "garson1234"}).status_code == 401
    login(client, "garson1", "yeniparola1")

    me = client.get("/api/auth/me", headers=admin).json()
    r = client.patch(f"/api/admin/users/{me['id']}", json={"is_active": False}, headers=admin)
    assert r.status_code == 400  # kendini kapatamazsın


def test_order_history_and_daily_report(client):
    admin = login(client, "admin", "admin12345")
    staff = login(client, "mutfak", "mutfak12345")
    place_order(client, quantity=1)
    cancelled = place_order(client, quantity=3).json()["id"]
    client.patch(f"/api/orders/{cancelled}/status", json={"status": "cancelled"}, headers=staff)

    history = client.get("/api/admin/orders", headers=admin).json()
    assert len(history) == 2
    assert history[0]["id"] == cancelled  # en yeni en üstte
    only_cancelled = client.get("/api/admin/orders?status=cancelled", headers=admin).json()
    assert [o["id"] for o in only_cancelled] == [cancelled]
    assert client.get("/api/admin/orders?day=2020-01-01", headers=admin).json() == []
    assert client.get("/api/admin/orders?day=dun", headers=admin).status_code == 422

    report = client.get("/api/admin/reports/daily", headers=admin).json()
    assert report["order_count"] == 1
    assert report["cancelled_count"] == 1
    assert report["revenue_cents"] == 12000


def test_static_pages_are_served(client):
    for page in ("/", "/menu.html", "/panel.html", "/kitchen.html", "/admin.html", "/js/common.js", "/js/panel.js", "/css/style.css"):
        assert client.get(page).status_code == 200, page
    assert client.get("/api/health").json() == {"status": "ok"}


def test_too_many_failed_logins_are_blocked(client):
    for _ in range(5):
        r = client.post("/api/auth/login", json={"username": "admin", "password": "yanlis"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin12345"})
    assert r.status_code == 429  # doğru parola bile bir süre kabul edilmez
    login(client, "mutfak", "mutfak12345")  # diğer hesaplar etkilenmez


# --- Ürün fotoğrafları -------------------------------------------------------------

PNG_1PX = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
           "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def test_item_photo_upload_replace_and_remove(client):
    admin = login(client, "admin", "admin12345")
    url = f"/api/admin/items/{client.item_id}/image"

    first = client.put(url, json={"data_url": PNG_1PX}, headers=admin)
    assert first.status_code == 200, first.text
    image = first.json()["image"]
    assert image.startswith("/uploads/") and image.endswith(".png")
    served = client.get(image)
    assert served.status_code == 200 and served.content.startswith(b"\x89PNG")

    # Müşteri menüsünde de görünür
    menu_json = client.get(f"/api/public/tables/{client.token}/menu").json()
    assert menu_json["categories"][0]["items"][0]["image"] == image

    # Yeni fotoğraf eskisinin yerini alır, eski dosya silinir
    second = client.put(url, json={"data_url": PNG_1PX}, headers=admin).json()["image"]
    assert second != image
    assert not (client.upload_dir / image.split("/")[-1]).exists()

    # Kaldırma
    removed = client.delete(url, headers=admin).json()
    assert removed["image"] == ""
    assert list(client.upload_dir.iterdir()) == []


def test_item_photo_rejects_non_images(client):
    import base64
    admin = login(client, "admin", "admin12345")
    url = f"/api/admin/items/{client.item_id}/image"
    svg = "data:image/png;base64," + base64.b64encode(b"<svg onload='alert(1)'></svg>").decode()
    r = client.put(url, json={"data_url": svg}, headers=admin)
    assert r.status_code == 400 and "JPEG" in r.json()["detail"]
    assert client.put(url, json={"data_url": "data:image/png;base64,@@@bozuk@@@"},
                      headers=admin).status_code == 400
    staff = login(client, "mutfak", "mutfak12345")
    assert client.put(url, json={"data_url": PNG_1PX}, headers=staff).status_code == 403


def test_deleting_item_deletes_its_photo(client):
    admin = login(client, "admin", "admin12345")
    image = client.put(f"/api/admin/items/{client.item_id}/image", json={"data_url": PNG_1PX},
                       headers=admin).json()["image"]
    client.delete(f"/api/admin/items/{client.item_id}", headers=admin)
    assert not (client.upload_dir / image.split("/")[-1]).exists()


# --- İlk kurulum ve kendi parolasını değiştirme ------------------------------------

@pytest.fixture
def fresh(tmp_path):
    """Hiç hesabı olmayan, kurulum kodu ayarlı yeni bir sunucu."""
    settings = Settings(
        cafe_name="Test Kafe", db_path=str(tmp_path / "fresh.db"),
        secret_key="test-anahtari-en-az-otuz-iki-bayt-uzunlukta", token_minutes=5,
        timezone="Europe/Nicosia", public_base_url="http://test",
        password_iterations=FAST_ITERATIONS, upload_dir=str(tmp_path / "uploads"),
        setup_code="kurulum-kodu-123",
    )
    with TestClient(create_app(settings)) as c:
        yield c


SETUP = {"setup_code": "kurulum-kodu-123", "username": "Sahip", "password": "benim-parolam-1"}


def test_setup_creates_first_admin_once(fresh):
    assert fresh.get("/api/auth/setup").json() == {"needed": True, "enabled": True}
    r = fresh.post("/api/auth/setup", json=SETUP)
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "admin"
    assert r.json()["user"]["username"] == "sahip"          # küçük harfe çevrilir
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert fresh.get("/api/admin/users", headers=headers).status_code == 200
    # Kurulum bir kez yapılır; ikincisi (doğru kodla bile) reddedilir.
    assert fresh.get("/api/auth/setup").json()["needed"] is False
    assert fresh.post("/api/auth/setup", json={**SETUP, "username": "baska"}).status_code == 409
    login(fresh, "sahip", "benim-parolam-1")


def test_setup_rejects_wrong_code_and_weak_input(fresh):
    assert fresh.post("/api/auth/setup", json={**SETUP, "setup_code": "yanlis-kod"}).status_code == 403
    assert fresh.post("/api/auth/setup", json={**SETUP, "password": "kisa"}).status_code == 422
    assert fresh.post("/api/auth/setup", json={**SETUP, "username": "a b"}).status_code == 422
    assert fresh.get("/api/auth/setup").json()["needed"] is True   # hiçbiri hesap açmadı


def test_setup_wrong_code_is_rate_limited(fresh):
    for _ in range(5):
        assert fresh.post("/api/auth/setup", json={**SETUP, "setup_code": "yanlis"}).status_code == 403
    assert fresh.post("/api/auth/setup", json=SETUP).status_code == 429


def test_setup_disabled_without_code(tmp_path):
    settings = Settings(
        cafe_name="K", db_path=str(tmp_path / "x.db"),
        secret_key="test-anahtari-en-az-otuz-iki-bayt-uzunlukta", token_minutes=5,
        timezone="Europe/Nicosia", public_base_url="http://test",
        password_iterations=FAST_ITERATIONS, upload_dir=str(tmp_path / "up"),
    )
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/auth/setup").json() == {"needed": True, "enabled": False}
        assert c.post("/api/auth/setup", json={**SETUP, "setup_code": "x" * 12}).status_code == 403


def test_user_changes_own_password(client):
    staff = login(client, "mutfak", "mutfak12345")
    body = {"current_password": "mutfak12345", "new_password": "yeni-mutfak-parola"}
    assert client.post("/api/auth/password", json=body).status_code == 401   # giriş şart
    assert client.post("/api/auth/password", json=body, headers=staff).status_code == 200
    bad = client.post("/api/auth/login", json={"username": "mutfak", "password": "mutfak12345"})
    assert bad.status_code == 401                                            # eskisi geçmez
    login(client, "mutfak", "yeni-mutfak-parola")


def test_change_password_checks_current_and_new(client):
    staff = login(client, "mutfak", "mutfak12345")
    r = client.post("/api/auth/password", headers=staff,
                    json={"current_password": "yanlis-parola", "new_password": "yeni-mutfak-parola"})
    assert r.status_code == 400
    r = client.post("/api/auth/password", headers=staff,
                    json={"current_password": "mutfak12345", "new_password": "mutfak12345"})
    assert r.status_code == 400
    r = client.post("/api/auth/password", headers=staff,
                    json={"current_password": "mutfak12345", "new_password": "kisa"})
    assert r.status_code == 422
    login(client, "mutfak", "mutfak12345")   # hiçbiri parolayı değiştirmedi

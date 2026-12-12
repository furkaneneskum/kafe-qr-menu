import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

# Testleri proje kök klasöründen "pytest" ile çalıştırınca app paketini bulabilmek için.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import connect, init_db  # noqa: E402
from app.services import menu, tables  # noqa: E402

# Testlerde parola özetini hızlı hesaplamak için düşük tekrar sayısı.
FAST_ITERATIONS = 1_000


@pytest.fixture
def conn():
    """Her test için sıfırdan, bellekte (dosyasız) bir veritabanı.

    Testler birbirini etkilemez: biri veri eklese bile diğeri temiz başlar.
    """
    c = connect(":memory:")
    init_db(c)
    yield c
    c.close()


@pytest.fixture
def now():
    return datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def sample(conn):
    """Küçük bir örnek menü ve iki masa."""
    drinks = menu.create_category(conn, "İçecekler", 1)
    desserts = menu.create_category(conn, "Tatlılar", 2)
    latte = menu.create_item(conn, drinks["id"], "Latte", 12000)
    tea = menu.create_item(conn, drinks["id"], "Çay", 3000)
    cake = menu.create_item(conn, desserts["id"], "Cheesecake", 15000)
    t1 = tables.create_table(conn, "Masa 1")
    t2 = tables.create_table(conn, "Masa 2")
    return {
        "drinks": drinks, "desserts": desserts,
        "latte": latte, "tea": tea, "cake": cake,
        "t1": t1, "t2": t2,
    }

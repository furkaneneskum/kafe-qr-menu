"""Veritabanı bağlantısı.

Bu projede ORM (SQLAlchemy gibi) kullanmıyoruz; Python'un kendi sqlite3
modülüyle doğrudan SQL yazıyoruz. Amaç, veritabanının nasıl çalıştığını
"sihir" olmadan görmek. ORM'e daha sonra geçtiğinde, onun arka planda ne
ürettiğini anlayabileceksin.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(db_path: str) -> sqlite3.Connection:
    if db_path != ":memory:":
        # Canlıda veritabanı kalıcı diskte (ör. /data/kafe.db) durur; klasör yoksa oluştur.
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI bir isteğin parçalarını farklı thread'lerde
    # çalıştırabilir. Her istek KENDİ bağlantısını aldığı için (paylaşılmadığı için)
    # bu güvenlidir.
    conn = sqlite3.connect(db_path, check_same_thread=False)
    # Satırlara row["name"] şeklinde, sütun adıyla erişebilmek için.
    conn.row_factory = sqlite3.Row
    # SQLite'ta yabancı anahtar (foreign key) kontrolü varsayılan olarak KAPALI.
    # Açmazsak var olmayan bir masaya sipariş eklenebilirdi.
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    migrate(conn)
    conn.commit()


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def migrate(conn: sqlite3.Connection) -> None:
    """Eski veritabanlarını yeni şemaya getirir (göç / migration).

    "CREATE TABLE IF NOT EXISTS" var olan tabloya yeni sütun EKLEMEZ. Canlıdaki
    veritabanı fotoğraf özelliğinden önce oluşturulduğu için eksik sütunu burada
    ekliyoruz. Her adım "zaten yapıldı mı?" diye kontrol eder; bu yüzden her
    açılışta güvenle çalışır. Büyük projelerde bu iş Alembic gibi araçlarla yapılır.
    """
    if "image" not in _columns(conn, "menu_items"):
        conn.execute("ALTER TABLE menu_items ADD COLUMN image TEXT NOT NULL DEFAULT ''")
        # Demo menüdeki ürünlere örnek görsellerini ata (gerçek fotoğraf yüklenene kadar).
        from app.demo_images import DEMO_IMAGES
        conn.executemany(
            "UPDATE menu_items SET image = ? WHERE name = ? AND image = ''",
            [(path, name) for name, path in DEMO_IMAGES.items()],
        )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_db_time(dt: datetime) -> str:
    """Zamanı her zaman UTC ve aynı biçimde saklarız; böylece metin olarak
    karşılaştırma (<, >) doğru sıralama verir."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def from_db_time(value: str) -> datetime:
    return datetime.fromisoformat(value)

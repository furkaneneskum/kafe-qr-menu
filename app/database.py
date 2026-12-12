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
    conn.commit()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_db_time(dt: datetime) -> str:
    """Zamanı her zaman UTC ve aynı biçimde saklarız; böylece metin olarak
    karşılaştırma (<, >) doğru sıralama verir."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def from_db_time(value: str) -> datetime:
    return datetime.fromisoformat(value)

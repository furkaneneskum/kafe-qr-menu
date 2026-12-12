import base64
import sqlite3

import pytest

from app.database import connect, init_db
from app.errors import BusinessRuleError
from app.services import images, menu


def test_detect_image_type():
    assert images.detect_image_type(b"\xff\xd8\xff\xe0rest") == "jpg"
    assert images.detect_image_type(b"\x89PNG\r\n\x1a\nrest") == "png"
    assert images.detect_image_type(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    assert images.detect_image_type(b"<svg></svg>") is None
    assert images.detect_image_type(b"GIF89a") is None


def test_decode_data_url_limits():
    ok = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xffabc").decode()
    assert images.decode_data_url(ok).startswith(b"\xff\xd8\xff")
    with pytest.raises(BusinessRuleError):
        images.decode_data_url("data:image/jpeg;base64,!!!")
    too_big = base64.b64encode(b"\xff\xd8\xff" + b"0" * images.MAX_BYTES).decode()
    with pytest.raises(BusinessRuleError, match="büyük"):
        images.decode_data_url(too_big)


def test_path_tricks_cannot_delete_outside_upload_dir(tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    victim = tmp_path / "kafe.db"
    victim.write_text("veri")
    images.delete_image_file("/uploads/../kafe.db", upload_dir)
    images.delete_image_file("/img/demo/latte.svg", upload_dir)
    assert victim.exists()


def test_migration_adds_image_column_to_old_database(tmp_path):
    """Fotoğraf özelliğinden önce oluşturulmuş (canlıdaki gibi) bir veritabanı."""
    path = tmp_path / "eski.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
                                 sort_order INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE menu_items (id INTEGER PRIMARY KEY AUTOINCREMENT, category_id INTEGER NOT NULL,
            name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', price_cents INTEGER NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 0);
        INSERT INTO categories (name) VALUES ('İçecekler');
        INSERT INTO menu_items (category_id, name, price_cents) VALUES (1, 'Latte', 12000);
        INSERT INTO menu_items (category_id, name, price_cents) VALUES (1, 'Özel Çay', 5000);
    """)
    old.commit()
    old.close()

    conn = connect(str(path))
    init_db(conn)   # göç burada çalışır
    init_db(conn)   # ikinci kez çalışması bir şey bozmaz
    items = {i["name"]: i["image"] for i in menu.list_items(conn)}
    assert items == {"Latte": "/img/demo/latte.svg", "Özel Çay": ""}


def test_seed_like_items_have_demo_images(conn):
    from app.demo_images import DEMO_IMAGES
    from pathlib import Path
    static = Path(__file__).resolve().parent.parent / "static"
    for path in DEMO_IMAGES.values():
        assert (static / path.lstrip("/")).exists(), path

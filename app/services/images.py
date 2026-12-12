"""Ürün fotoğrafları.

Yönetici panelindeki tarayıcı fotoğrafı küçültüp base64 metin olarak gönderir.
Burada:
  1. Metni baytlara çeviririz.
  2. Dosyanın GERÇEKTEN resim olup olmadığını ilk baytlarına ("imza") bakarak
     anlarız. Dosya adına ya da tarayıcının söylediği türe güvenmeyiz: biri
     "foto.jpg" adıyla zararlı bir HTML/SVG dosyası gönderebilir.
  3. Tahmin edilemeyen rastgele bir adla kalıcı diske kaydederiz.
"""

import base64
import binascii
import secrets
import sqlite3
from pathlib import Path

from app.errors import BusinessRuleError
from app.services.menu import get_item

MAX_BYTES = 2_000_000  # 2 MB; tarayıcı zaten ~150 KB'a küçültür
UPLOAD_PREFIX = "/uploads/"


def detect_image_type(data: bytes) -> str | None:
    """Dosya imzasından uzantıyı bulur; desteklenmeyen türde None döner."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def decode_data_url(data_url: str) -> bytes:
    """'data:image/jpeg;base64,....' biçimindeki metni baytlara çevirir."""
    _, sep, payload = data_url.partition(",")
    if not sep:
        payload = data_url
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise BusinessRuleError("Fotoğraf verisi okunamadı.")
    if not data:
        raise BusinessRuleError("Fotoğraf boş.")
    if len(data) > MAX_BYTES:
        raise BusinessRuleError("Fotoğraf çok büyük (en fazla 2 MB).")
    return data


def _delete_file(image: str, upload_dir: Path) -> None:
    # Sadece bizim yüklediğimiz dosyalar silinir; demo görselleri (/img/...) dokunulmaz.
    if image.startswith(UPLOAD_PREFIX):
        name = Path(image[len(UPLOAD_PREFIX):]).name  # "../" gibi hilelere karşı sadece dosya adı
        (upload_dir / name).unlink(missing_ok=True)


def save_item_image(conn: sqlite3.Connection, item_id: int, data_url: str,
                    upload_dir: Path) -> dict:
    item = get_item(conn, item_id)
    data = decode_data_url(data_url)
    ext = detect_image_type(data)
    if ext is None:
        raise BusinessRuleError("Sadece JPEG, PNG veya WebP fotoğraf yüklenebilir.")

    upload_dir.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(8)}.{ext}"
    (upload_dir / name).write_bytes(data)
    conn.execute("UPDATE menu_items SET image = ? WHERE id = ?", (UPLOAD_PREFIX + name, item_id))
    _delete_file(item["image"], upload_dir)  # eski fotoğrafı temizle
    return get_item(conn, item_id)


def remove_item_image(conn: sqlite3.Connection, item_id: int, upload_dir: Path) -> dict:
    item = get_item(conn, item_id)
    conn.execute("UPDATE menu_items SET image = '' WHERE id = ?", (item_id,))
    _delete_file(item["image"], upload_dir)
    return get_item(conn, item_id)


def delete_image_file(image: str, upload_dir: Path) -> None:
    _delete_file(image, upload_dir)

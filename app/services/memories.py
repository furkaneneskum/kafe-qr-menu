"""Anı fotoğrafları: müşteri QR menüden fotoğraf bırakır, herkes görür, yönetici siler."""

import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from app.database import to_db_time
from app.errors import BusinessRuleError, NotFoundError
from app.services import images

MAX_PER_HOUR = 5       # aynı masadan saatte en fazla bu kadar fotoğraf
MAX_TOTAL = 200        # duvarda tutulan en fazla fotoğraf; fazlası en eskiden silinir


def list_memories(conn: sqlite3.Connection, limit: int = 60) -> list[dict]:
    rows = conn.execute(
        "SELECT id, image, caption, created_at FROM memories ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def add_memory(conn: sqlite3.Connection, table_id: int, data_url: str, caption: str,
               upload_dir: Path, now: datetime) -> dict:
    created = to_db_time(now)
    since = to_db_time(now - timedelta(hours=1))
    recent = conn.execute(
        "SELECT COUNT(*) FROM memories WHERE table_id = ? AND created_at >= ?", (table_id, since)
    ).fetchone()[0]
    if recent >= MAX_PER_HOUR:
        raise BusinessRuleError("Çok fazla fotoğraf yüklendi, biraz sonra tekrar deneyin.")

    data = images.decode_data_url(data_url)
    ext = images.detect_image_type(data)
    if ext is None:
        raise BusinessRuleError("Sadece JPEG, PNG veya WebP fotoğraf yüklenebilir.")
    upload_dir.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(8)}.{ext}"
    (upload_dir / name).write_bytes(data)
    cur = conn.execute(
        "INSERT INTO memories (table_id, image, caption, created_at) VALUES (?, ?, ?, ?)",
        (table_id, images.UPLOAD_PREFIX + name, caption.strip(), created),
    )
    # Duvar dolunca en eski fotoğrafları sil.
    old = conn.execute(
        "SELECT id, image FROM memories ORDER BY id DESC LIMIT -1 OFFSET ?", (MAX_TOTAL,)
    ).fetchall()
    for row in old:
        conn.execute("DELETE FROM memories WHERE id = ?", (row["id"],))
        images.delete_image_file(row["image"], upload_dir)
    return {"id": cur.lastrowid, "image": images.UPLOAD_PREFIX + name,
            "caption": caption.strip(), "created_at": created}


def delete_memory(conn: sqlite3.Connection, memory_id: int, upload_dir: Path) -> None:
    row = conn.execute("SELECT image FROM memories WHERE id = ?", (memory_id,)).fetchone()
    if row is None:
        raise NotFoundError("Fotoğraf bulunamadı.")
    conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
    images.delete_image_file(row["image"], upload_dir)

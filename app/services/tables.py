import secrets
import sqlite3

from app.errors import BusinessRuleError, ConflictError, NotFoundError


def _new_token() -> str:
    # secrets modülü kriptografik olarak güvenli rastgelelik üretir.
    # random modülü tahmin edilebilir olduğu için güvenlik işlerinde kullanılmaz.
    return secrets.token_urlsafe(12)


def _table(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "qr_token": row["qr_token"],
        "is_active": bool(row["is_active"]),
    }


def list_tables(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM cafe_tables ORDER BY id").fetchall()
    return [_table(r) for r in rows]


def get_table(conn: sqlite3.Connection, table_id: int) -> dict:
    row = conn.execute("SELECT * FROM cafe_tables WHERE id = ?", (table_id,)).fetchone()
    if row is None:
        raise NotFoundError("Masa bulunamadı.")
    return _table(row)


def get_table_by_token(conn: sqlite3.Connection, token: str) -> dict:
    """QR koddan gelen müşteri için. Pasif masalar da 'bulunamadı' sayılır."""
    row = conn.execute(
        "SELECT * FROM cafe_tables WHERE qr_token = ? AND is_active = 1", (token,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Masa bulunamadı. QR kodu tekrar okutun.")
    return _table(row)


def create_table(conn: sqlite3.Connection, name: str) -> dict:
    name = name.strip()
    if not name:
        raise BusinessRuleError("Masa adı boş olamaz.")
    try:
        cur = conn.execute(
            "INSERT INTO cafe_tables (name, qr_token) VALUES (?, ?)", (name, _new_token())
        )
    except sqlite3.IntegrityError:
        raise ConflictError("Bu isimde bir masa zaten var.")
    return get_table(conn, cur.lastrowid)


def update_table(conn: sqlite3.Connection, table_id: int, name: str | None = None,
                 is_active: bool | None = None) -> dict:
    current = get_table(conn, table_id)
    new_name = current["name"] if name is None else name.strip()
    new_active = current["is_active"] if is_active is None else is_active
    if not new_name:
        raise BusinessRuleError("Masa adı boş olamaz.")
    try:
        conn.execute(
            "UPDATE cafe_tables SET name = ?, is_active = ? WHERE id = ?",
            (new_name, int(new_active), table_id),
        )
    except sqlite3.IntegrityError:
        raise ConflictError("Bu isimde bir masa zaten var.")
    return get_table(conn, table_id)


def regenerate_token(conn: sqlite3.Connection, table_id: int) -> dict:
    """QR kod fotoğraflanıp dışarıdan kötüye kullanılırsa eski linki geçersiz kılar."""
    get_table(conn, table_id)
    conn.execute("UPDATE cafe_tables SET qr_token = ? WHERE id = ?", (_new_token(), table_id))
    return get_table(conn, table_id)

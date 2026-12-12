import sqlite3

from app.database import to_db_time, utc_now
from app.errors import BusinessRuleError, ConflictError, NotFoundError
from app.security import hash_password, verify_password

ROLES = ("admin", "staff")


def _public(row: sqlite3.Row) -> dict:
    # password_hash bilerek dışarı verilmez.
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
    }


def create_user(conn: sqlite3.Connection, username: str, password: str, role: str,
                iterations: int) -> dict:
    username = username.strip().lower()
    if role not in ROLES:
        raise BusinessRuleError(f"Geçersiz rol: {role}")
    if len(password) < 8:
        raise BusinessRuleError("Parola en az 8 karakter olmalı.")
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username, hash_password(password, iterations), role, to_db_time(utc_now())),
        )
    except sqlite3.IntegrityError:
        raise ConflictError("Bu kullanıcı adı zaten var.")
    return get_user(conn, cur.lastrowid)


def count_users(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def create_first_admin(conn: sqlite3.Connection, username: str, password: str,
                       iterations: int) -> dict:
    """Hiç hesap yokken ilk yöneticiyi açar.

    "Hesap var mı?" kontrolü ve ekleme TEK SQL komutunda yapılır. İki kişi aynı
    anda kurulum yapmaya kalksa bile yalnızca biri başarılı olur.
    """
    username = username.strip().lower()
    if len(password) < 8:
        raise BusinessRuleError("Parola en az 8 karakter olmalı.")
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, role, created_at) "
        "SELECT ?, ?, 'admin', ? WHERE NOT EXISTS (SELECT 1 FROM users)",
        (username, hash_password(password, iterations), to_db_time(utc_now())),
    )
    if cur.rowcount == 0:
        raise ConflictError("Kurulum zaten yapılmış.")
    return get_user(conn, cur.lastrowid)


def get_user(conn: sqlite3.Connection, user_id: int) -> dict:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise NotFoundError("Kullanıcı bulunamadı.")
    return _public(row)


def list_users(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    return [_public(r) for r in rows]


def set_user_active(conn: sqlite3.Connection, user_id: int, is_active: bool) -> dict:
    get_user(conn, user_id)
    conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(is_active), user_id))
    return get_user(conn, user_id)


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM users WHERE username = ?", (username.strip().lower(),)
    ).fetchone()
    # "Kullanıcı yok" ve "parola yanlış" durumlarına aynı cevabı veririz;
    # böylece saldırgan hangi kullanıcı adlarının var olduğunu öğrenemez.
    if row is None or not row["is_active"]:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return _public(row)


def set_password(conn: sqlite3.Connection, user_id: int, password: str, iterations: int) -> dict:
    get_user(conn, user_id)
    if len(password) < 8:
        raise BusinessRuleError("Parola en az 8 karakter olmalı.")
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (hash_password(password, iterations), user_id),
    )
    return get_user(conn, user_id)

import sqlite3

from app.errors import BusinessRuleError, ConflictError, NotFoundError


# --- Kategoriler -------------------------------------------------------------

def _category(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "name": row["name"], "sort_order": row["sort_order"]}


def list_categories(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM categories ORDER BY sort_order, id").fetchall()
    return [_category(r) for r in rows]


def get_category(conn: sqlite3.Connection, category_id: int) -> dict:
    row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    if row is None:
        raise NotFoundError("Kategori bulunamadı.")
    return _category(row)


def create_category(conn: sqlite3.Connection, name: str, sort_order: int = 0) -> dict:
    name = name.strip()
    if not name:
        raise BusinessRuleError("Kategori adı boş olamaz.")
    try:
        cur = conn.execute(
            "INSERT INTO categories (name, sort_order) VALUES (?, ?)", (name, sort_order)
        )
    except sqlite3.IntegrityError:
        raise ConflictError("Bu isimde bir kategori zaten var.")
    return get_category(conn, cur.lastrowid)


def update_category(conn: sqlite3.Connection, category_id: int, **fields) -> dict:
    current = get_category(conn, category_id)
    name = fields.get("name", current["name"]).strip()
    sort_order = fields.get("sort_order", current["sort_order"])
    if not name:
        raise BusinessRuleError("Kategori adı boş olamaz.")
    try:
        conn.execute(
            "UPDATE categories SET name = ?, sort_order = ? WHERE id = ?",
            (name, sort_order, category_id),
        )
    except sqlite3.IntegrityError:
        raise ConflictError("Bu isimde bir kategori zaten var.")
    return get_category(conn, category_id)


def delete_category(conn: sqlite3.Connection, category_id: int) -> None:
    get_category(conn, category_id)
    count = conn.execute(
        "SELECT COUNT(*) FROM menu_items WHERE category_id = ?", (category_id,)
    ).fetchone()[0]
    if count:
        raise ConflictError("İçinde ürün olan kategori silinemez. Önce ürünleri taşı ya da sil.")
    conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))


# --- Ürünler -----------------------------------------------------------------

ITEM_FIELDS = ("category_id", "name", "description", "price_cents", "is_available", "sort_order")


def _item(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "category_id": row["category_id"],
        "name": row["name"],
        "description": row["description"],
        "price_cents": row["price_cents"],
        "is_available": bool(row["is_available"]),
        "sort_order": row["sort_order"],
        "image": row["image"],
    }


def _validate_item(data: dict) -> None:
    if not data["name"].strip():
        raise BusinessRuleError("Ürün adı boş olamaz.")
    if data["price_cents"] < 0:
        raise BusinessRuleError("Fiyat negatif olamaz.")


def list_items(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM menu_items ORDER BY category_id, sort_order, id").fetchall()
    return [_item(r) for r in rows]


def get_item(conn: sqlite3.Connection, item_id: int) -> dict:
    row = conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise NotFoundError("Ürün bulunamadı.")
    return _item(row)


def create_item(conn: sqlite3.Connection, category_id: int, name: str, price_cents: int,
                description: str = "", is_available: bool = True, sort_order: int = 0) -> dict:
    get_category(conn, category_id)  # kategori yoksa NotFoundError
    data = {"name": name, "price_cents": price_cents}
    _validate_item(data)
    cur = conn.execute(
        """INSERT INTO menu_items
               (category_id, name, description, price_cents, is_available, sort_order)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (category_id, name.strip(), description.strip(), price_cents, int(is_available), sort_order),
    )
    return get_item(conn, cur.lastrowid)


def update_item(conn: sqlite3.Connection, item_id: int, **fields) -> dict:
    """Sadece gönderilen alanları günceller (kısmi güncelleme / PATCH)."""
    current = get_item(conn, item_id)
    unknown = set(fields) - set(ITEM_FIELDS)
    if unknown:
        raise BusinessRuleError(f"Bilinmeyen alan: {', '.join(sorted(unknown))}")
    data = {**current, **fields}
    _validate_item(data)
    if data["category_id"] != current["category_id"]:
        get_category(conn, data["category_id"])
    conn.execute(
        """UPDATE menu_items
              SET category_id = ?, name = ?, description = ?, price_cents = ?,
                  is_available = ?, sort_order = ?
            WHERE id = ?""",
        (data["category_id"], data["name"].strip(), data["description"].strip(),
         data["price_cents"], int(data["is_available"]), data["sort_order"], item_id),
    )
    return get_item(conn, item_id)


def delete_item(conn: sqlite3.Connection, item_id: int) -> str:
    """Ürünü siler ve varsa fotoğrafının adresini döner (dosyayı çağıran siler)."""
    item = get_item(conn, item_id)
    # Eski siparişlerdeki satırlar silinmez: menu_item_id NULL olur (ON DELETE SET NULL),
    # ama ürün adı ve fiyatı sipariş anında kopyalandığı için kayıt eksiksiz kalır.
    conn.execute("DELETE FROM menu_items WHERE id = ?", (item_id,))
    return item["image"]


# --- Müşterinin gördüğü menü --------------------------------------------------

def get_public_menu(conn: sqlite3.Connection) -> list[dict]:
    """Kategorileri içlerindeki satıştaki ürünlerle birlikte döner.

    Her kategori için ayrı sorgu atmak yerine (N+1 sorgu problemi) tek bir
    JOIN sorgusuyla hepsini alıp Python'da grupluyoruz.
    """
    rows = conn.execute(
        """SELECT c.id AS category_id, c.name AS category_name,
                  m.id, m.name, m.description, m.price_cents, m.image
             FROM categories c
             JOIN menu_items m ON m.category_id = c.id
            WHERE m.is_available = 1
            ORDER BY c.sort_order, c.id, m.sort_order, m.id"""
    ).fetchall()

    categories: dict[int, dict] = {}
    for r in rows:
        cat = categories.setdefault(
            r["category_id"], {"id": r["category_id"], "name": r["category_name"], "items": []}
        )
        cat["items"].append({
            "id": r["id"],
            "name": r["name"],
            "description": r["description"],
            "price_cents": r["price_cents"],
            "image": r["image"],
        })
    return list(categories.values())  # dict ekleme sırasını korur

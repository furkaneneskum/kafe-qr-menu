-- Kafe QR Menü veritabanı şeması
-- Her tablo "IF NOT EXISTS" ile oluşturulur; uygulama her açıldığında bu dosya
-- güvenle tekrar çalıştırılabilir.

-- Personel hesapları. Müşterilerin hesabı yok: onlar masadaki QR kod ile gelir.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,              -- asla düz parola saklanmaz
    role          TEXT    NOT NULL CHECK (role IN ('admin', 'staff')),
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT    NOT NULL
);

-- Menü kategorileri: Sıcak İçecekler, Tatlılar ...
CREATE TABLE IF NOT EXISTS categories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- Menüdeki ürünler. Fiyat kuruş cinsinden tam sayı (INTEGER) tutulur:
-- 0.1 + 0.2 gibi ondalık hesap hataları parada kabul edilemez.
CREATE TABLE IF NOT EXISTS menu_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id  INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    name         TEXT    NOT NULL,
    description  TEXT    NOT NULL DEFAULT '',
    price_cents  INTEGER NOT NULL CHECK (price_cents >= 0),
    is_available INTEGER NOT NULL DEFAULT 1,     -- "tükendi" durumu için
    sort_order   INTEGER NOT NULL DEFAULT 0,
    image        TEXT    NOT NULL DEFAULT ''     -- fotoğrafın adresi, ör. /uploads/ab12.jpg
);

-- Kafedeki masalar. qr_token tahmin edilemeyen rastgele bir değer:
-- QR kodun içindeki link bu token'ı taşır, böylece kimse "masa 5" yerine
-- "masa 6" yazarak başka masaya sipariş veremez.
CREATE TABLE IF NOT EXISTS cafe_tables (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT    NOT NULL UNIQUE,
    qr_token  TEXT    NOT NULL UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id    INTEGER NOT NULL REFERENCES cafe_tables(id),
    status      TEXT    NOT NULL DEFAULT 'received'
                CHECK (status IN ('received', 'preparing', 'ready', 'served', 'paid', 'cancelled')),
    note        TEXT    NOT NULL DEFAULT '',
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    created_at  TEXT    NOT NULL,                -- UTC, ISO 8601
    updated_at  TEXT    NOT NULL
);

-- Mutfak ekranı sürekli "status" ile, raporlar "created_at" ile arama yapar.
-- İndeks, bu aramaların tüm tabloyu taramadan yapılmasını sağlar.
CREATE INDEX IF NOT EXISTS idx_orders_status  ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);

-- Bir siparişin satırları. Ürünün adı ve fiyatı sipariş anında KOPYALANIR
-- (snapshot). Yarın latte'nin fiyatı değişse bile eski siparişin tutarı değişmez.
CREATE TABLE IF NOT EXISTS order_items (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id         INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    menu_item_id     INTEGER REFERENCES menu_items(id) ON DELETE SET NULL,
    item_name        TEXT    NOT NULL,
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
    quantity         INTEGER NOT NULL CHECK (quantity > 0),
    note             TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);

-- "Garson çağır" ve "Hesap iste" butonları.
CREATE TABLE IF NOT EXISTS service_requests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id    INTEGER NOT NULL REFERENCES cafe_tables(id),
    kind        TEXT    NOT NULL CHECK (kind IN ('waiter', 'bill')),
    status      TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    created_at  TEXT    NOT NULL,
    resolved_at TEXT
);

-- Müşterilerin QR menüden bıraktığı anı fotoğrafları (yönetici silebilir).
CREATE TABLE IF NOT EXISTS memories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    table_id   INTEGER REFERENCES cafe_tables(id) ON DELETE SET NULL,
    image      TEXT    NOT NULL,
    caption    TEXT    NOT NULL DEFAULT '',
    created_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at);

-- Kafe bilgileri (Instagram, telefon): yönetici Ayarlar sekmesinden değiştirir.
CREATE TABLE IF NOT EXISTS site_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

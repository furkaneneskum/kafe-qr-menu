"""İlk kurulum verisi: personel hesapları, örnek menü ve masalar.

Çalıştırmak için:  python -m app.seed
Sadece veritabanı BOŞSA veri ekler; mevcut veriyi bozmaz. Bu yüzden canlıda
her açılışta güvenle çalıştırılabilir.

Canlıda (KAFE_ENV=production) parolalar KAFE_ADMIN_PASSWORD ve
KAFE_STAFF_PASSWORD ortam değişkenlerinden gelmek ZORUNDA; demo parolalar
kullanılmaz ve ekrana yazdırılmaz.
"""

import os

from app.config import ConfigError, load_settings
from app.demo_images import DEMO_IMAGES
from app.database import connect, init_db
from app.services import menu, tables, users

DEMO_MENU = {
    "Sıcak İçecekler": [
        ("Türk Kahvesi", "Közde, lokum ile", 9000),
        ("Filtre Kahve", "Günün çekirdeği", 10000),
        ("Latte", "Espresso ve buharla ısıtılmış süt", 12000),
        ("Cappuccino", "Bol köpüklü", 12000),
        ("Çay", "İnce belli bardakta", 3000),
    ],
    "Soğuk İçecekler": [
        ("Ev Yapımı Limonata", "Taze nane ile", 9500),
        ("Iced Latte", "Buzlu", 13000),
        ("Ayran", "", 4000),
    ],
    "Yiyecekler": [
        ("Hellimli Tost", "Hellim, domates, nane", 16000),
        ("Kaşarlı Tost", "", 13000),
        ("Kahvaltı Tabağı", "Hellim, zeytin, yumurta, domates, salatalık", 32000),
    ],
    "Tatlılar": [
        ("San Sebastian Cheesecake", "", 18000),
        ("Sufle", "Sıcak servis, yaklaşık 10 dk", 16000),
        ("Brownie", "Dondurma ile", 15000),
    ],
}


def seed() -> None:
    settings = load_settings()
    conn = connect(settings.db_path)
    init_db(conn)

    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        print("İlk kurulum daha önce yapılmış, veri eklenmedi.")
        return

    if settings.is_production:
        admin_pw = os.environ.get("KAFE_ADMIN_PASSWORD", "")
        staff_pw = os.environ.get("KAFE_STAFF_PASSWORD", "")
        if len(admin_pw) < 10 or len(staff_pw) < 10:
            raise ConfigError("Canlıda KAFE_ADMIN_PASSWORD ve KAFE_STAFF_PASSWORD "
                              "en az 10 karakter olarak ayarlanmalı.")
    else:
        admin_pw = os.environ.get("KAFE_ADMIN_PASSWORD", "admin12345")
        staff_pw = os.environ.get("KAFE_STAFF_PASSWORD", "mutfak12345")
    users.create_user(conn, "admin", admin_pw, "admin", settings.password_iterations)
    users.create_user(conn, "mutfak", staff_pw, "staff", settings.password_iterations)

    for order, (cat_name, items) in enumerate(DEMO_MENU.items(), start=1):
        cat = menu.create_category(conn, cat_name, order)
        for i, (name, desc, price) in enumerate(items):
            item = menu.create_item(conn, cat["id"], name, price, desc, sort_order=i)
            if name in DEMO_IMAGES:
                conn.execute("UPDATE menu_items SET image = ? WHERE id = ?",
                             (DEMO_IMAGES[name], item["id"]))

    created = [tables.create_table(conn, f"Masa {n}") for n in range(1, 7)]
    conn.commit()

    print("İlk kurulum verisi eklendi.\n")
    if settings.is_production:
        print("  Hesaplar: admin ve mutfak (parolalar ortam değişkenlerinde)\n")
    else:
        print(f"  Yönetici : admin / {admin_pw}")
        print(f"  Mutfak   : mutfak / {staff_pw}\n")
    print("Masa linkleri (QR kodların içeriği):")
    for t in created:
        print(f"  {t['name']}: {settings.public_base_url}/menu.html?t={t['qr_token']}")


def maybe_import_photos() -> None:
    if os.environ.get("KAFE_DEMO_PHOTOS") != "1":
        return
    from pathlib import Path

    from app.demo_photos import import_demo_photos
    settings = load_settings()
    conn = connect(settings.db_path)
    init_db(conn)
    with conn:
        changed = import_demo_photos(conn, Path(settings.upload_dir))
    conn.close()
    if changed:
        print(f"Demo fotoğrafları indirildi: {len(changed)} ürün")


if __name__ == "__main__":
    seed()
    maybe_import_photos()

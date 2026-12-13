"""İlk kurulum verisi: personel hesapları, örnek menü ve masalar.

Çalıştırmak için:  python -m app.seed
Sadece veritabanı BOŞSA veri ekler; mevcut veriyi bozmaz. Bu yüzden canlıda
her açılışta güvenle çalıştırılabilir.

Canlıda (KAFE_ENV=production) demo parolalar kullanılmaz. İlk yönetici hesabı
iki yoldan biriyle açılır:
  1) Önerilen: KAFE_SETUP_CODE ayarla, panelde "İlk kurulum" formunu doldur.
     Parolayı sen tarayıcıda yazarsın; hiçbir yere kaydedilmez, sunucu da görmez.
  2) KAFE_ADMIN_PASSWORD ve KAFE_STAFF_PASSWORD ile hesapları açılışta oluştur.
"""

import os

from app.config import ConfigError, load_settings
from app.demo_images import DEMO_IMAGES
from app.database import connect, init_db
from app.services import menu, site, tables, users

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


def maybe_reset_passwords(conn, iterations: int) -> None:
    """Parolasını unutan için TEK SEFERLİK kurtarma yolu.

    KAFE_RESET_USER (kullanıcı adı) ve KAFE_RESET_PASSWORD (yeni parola)
    birlikte tanımlıysa o kullanıcının parolası açılışta değiştirilir. İş bitince
    iki değişken de silinmeli; yoksa her açılışta parola yeniden yazılır.
    Parolayı değişkene yalnızca sahibi yazar; kod onu ekrana basmaz.
    """
    username = os.environ.get("KAFE_RESET_USER", "").strip().lower()
    new_pw = os.environ.get("KAFE_RESET_PASSWORD", "")
    if not username and not new_pw:
        return
    if not username or len(new_pw) < 10:
        raise ConfigError("Sıfırlama için KAFE_RESET_USER ve en az 10 karakterlik "
                          "KAFE_RESET_PASSWORD birlikte verilmeli.")
    row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        print(f"'{username}' kullanıcısı bulunamadı, parola değiştirilmedi.")
        return
    users.set_password(conn, row["id"], new_pw, iterations)
    conn.commit()
    print(f"'{username}' parolası sıfırlandı. KAFE_RESET_USER ve KAFE_RESET_PASSWORD değişkenlerini şimdi silin.")


def seed() -> None:
    settings = load_settings()
    conn = connect(settings.db_path)
    init_db(conn)
    maybe_reset_passwords(conn, settings.password_iterations)

    no_users = users.count_users(conn) == 0
    no_menu = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0
    # Demo menüyü yalnızca gerçekten İLK açılışta (ne hesap ne menü varken) ekleriz.
    # Hesap varsa kafe sahibi menüyü kendi düzenlemiştir; boşaltsa bile geri gelmez.
    first_run = no_users and no_menu

    admin_pw = staff_pw = None
    if no_users:
        admin_pw = os.environ.get("KAFE_ADMIN_PASSWORD", "")
        staff_pw = os.environ.get("KAFE_STAFF_PASSWORD", "")
        if settings.is_production:
            # Canlıda parola vermek isteğe bağlı: vermezsen ilk yönetici hesabını
            # panelde "İlk kurulum" ekranından, KAFE_SETUP_CODE ile kendin açarsın.
            if admin_pw or staff_pw:
                if len(admin_pw) < 10 or len(staff_pw) < 10:
                    raise ConfigError("KAFE_ADMIN_PASSWORD ve KAFE_STAFF_PASSWORD birlikte, "
                                      "en az 10 karakter olarak verilmeli.")
            elif len(settings.setup_code) < 8:
                raise ConfigError("Hesap yok: ya KAFE_SETUP_CODE (en az 8 karakter) "
                                  "ya da KAFE_ADMIN_PASSWORD ile KAFE_STAFF_PASSWORD ayarlanmalı.")
        else:
            admin_pw = admin_pw or "admin12345"
            staff_pw = staff_pw or "mutfak12345"
        if admin_pw:
            users.create_user(conn, "admin", admin_pw, "admin", settings.password_iterations)
            users.create_user(conn, "mutfak", staff_pw, "staff", settings.password_iterations)
            conn.commit()

    if not first_run:
        print("İlk kurulum verisi daha önce eklenmiş." if not no_users else
              "Hesap yok: panelden (/panel.html) ilk yönetici hesabını açın.")
        return

    for order, (cat_name, items) in enumerate(DEMO_MENU.items(), start=1):
        cat = menu.create_category(conn, cat_name, order)
        for i, (name, desc, price) in enumerate(items):
            item = menu.create_item(conn, cat["id"], name, price, desc, sort_order=i)
            if name in DEMO_IMAGES:
                conn.execute("UPDATE menu_items SET image = ? WHERE id = ?",
                             (DEMO_IMAGES[name], item["id"]))

    created = [tables.create_table(conn, f"Masa {n}") for n in range(1, 7)]
    # Instagram ve telefon: ortam değişkeninden; demo kurulumda örnek değerler.
    demo = os.environ.get("KAFE_DEMO_PHOTOS") == "1"
    site.set_info(conn, os.environ.get("KAFE_INSTAGRAM", "kafe" if demo else ""),
                  os.environ.get("KAFE_PHONE", "0392 000 00 00" if demo else ""))
    conn.commit()

    print("İlk kurulum verisi eklendi.\n")
    if not admin_pw:
        print("  Hesap yok: /panel.html adresinde ilk yönetici hesabını kurulum koduyla açın.\n")
    elif settings.is_production:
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

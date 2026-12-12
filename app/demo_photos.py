"""Demo menü için gerçek fotoğraflar (Unsplash, ücretsiz Unsplash Lisansı).

KAFE_DEMO_PHOTOS=1 ayarlıysa sunucu açılırken (python -m app.seed) hâlâ çizim
görseli kullanan demo ürünler için bu fotoğraflar indirilir ve kalıcı diske
kaydedilir. Yöneticinin kendi yüklediği fotoğraflara dokunulmaz; bir kez
indirildikten sonra tekrar indirilmez.

Fotoğrafçılar README'deki "Fotoğraflar" bölümünde listelenmiştir.
"""

import secrets
import sqlite3
import urllib.request
from pathlib import Path

from app.services.images import MAX_BYTES, UPLOAD_PREFIX, detect_image_type

# Ürün adı -> (Unsplash fotoğraf kimliği, fotoğrafçı)
DEMO_PHOTOS = {
    "Türk Kahvesi": ("photo-1774529233247-d3f34ed11994", "Amanuel Kebede"),
    "Filtre Kahve": ("photo-1671187013461-5712c498d808", "Behnam Norouzi"),
    "Latte": ("photo-1593443320739-77f74939d0da", "tabitha turner"),
    "Cappuccino": ("photo-1760306081298-93e10f2be897", "Haberdoedas"),
    "Çay": ("photo-1770162151467-cd1465c79aed", "Atiyeh Fathi"),
    "Ev Yapımı Limonata": ("photo-1623084918745-700fd8929eee", "Laura Chouette"),
    "Iced Latte": ("photo-1761673930163-8d3d6d73cd7a", "Hannah Reid"),
    "Ayran": ("photo-1630409346699-79481a79db52", "Mario Raj"),
    "Hellimli Tost": ("photo-1621852004158-f3bc188ace2d", "jack shingai"),
    "Kaşarlı Tost": ("photo-1475090169767-40ed8d18f67d", "Asnim Ansari"),
    "Kahvaltı Tabağı": ("photo-1661685452870-e89b6e8c14fa", "Igor Sporynin"),
    "San Sebastian Cheesecake": ("photo-1638519651608-412009302a02", "Luna Hu"),
    "Sufle": ("photo-1617305855058-336d24456869", "Max Griss"),
    "Brownie": ("photo-1606884285898-277317a7bf12", "Junel Mujar"),
}

URL = "https://images.unsplash.com/{photo_id}?w=800&h=800&fit=crop&q=80&fm=jpg"


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "kafe-qr-menu"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(MAX_BYTES + 1)


def import_demo_photos(conn: sqlite3.Connection, upload_dir: Path, fetch=download) -> list[str]:
    """Çizim görselli demo ürünlere fotoğraf indirir; değişen ürünlerin adını döner.

    fetch parametresi testlerde internete çıkmadan sahte bir indirici vermek için var.
    """
    rows = conn.execute(
        "SELECT id, name FROM menu_items WHERE image LIKE '/img/demo/%'"
    ).fetchall()
    upload_dir.mkdir(parents=True, exist_ok=True)
    changed = []
    for row in rows:
        if row["name"] not in DEMO_PHOTOS:
            continue
        photo_id, _ = DEMO_PHOTOS[row["name"]]
        try:
            data = fetch(URL.format(photo_id=photo_id))
        except OSError as exc:  # ağ hatası: çizim görseli kalır, uygulama yine açılır
            print(f"  {row['name']}: indirilemedi ({exc})")
            continue
        if len(data) > MAX_BYTES or detect_image_type(data) != "jpg":
            print(f"  {row['name']}: beklenmeyen dosya, atlandı")
            continue
        name = f"{secrets.token_hex(8)}.jpg"
        (upload_dir / name).write_bytes(data)
        conn.execute("UPDATE menu_items SET image = ? WHERE id = ?", (UPLOAD_PREFIX + name, row["id"]))
        changed.append(row["name"])
    return changed

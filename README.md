# Cafe QR Menu and Ordering System

Kafeler için geliştirdiğim QR kodlu menü ve sipariş uygulaması. Müşteri masadaki QR kodu okutup fotoğraflı menüden sipariş verir, garson çağırır ve anı fotoğrafı bırakır; personel siparişleri, menüyü, masaları ve raporu tek bir panelden yönetir. Python, FastAPI ve SQLite ile geliştirdim, Render üzerinde yayınladım.

## Ekran görüntüleri

**Müşteri (telefon)**

<p>
  <img src="docs/screenshots/musteri-menu.png" width="250" alt="Fotoğraflı menü">
  <img src="docs/screenshots/musteri-menu-yiyecek-tatli.png" width="250" alt="Yiyecek ve tatlılar">
  <img src="docs/screenshots/musteri-sepet.png" width="250" alt="Sepet">
</p>

**Personel paneli**

![Siparişler](docs/screenshots/panel-siparisler.png)
![Günlük rapor](docs/screenshots/panel-rapor.png)
![Menü yönetimi](docs/screenshots/panel-menu.png)

> Yukarıdaki ekran görüntülerinde örnek (demo) menü ve sipariş verisi vardır.

## Özellikler

**Müşteri (giriş gerekmez, QR ile)**
- Kategorilere ayrılmış, fotoğraflı sade mobil menü; sepet ve sipariş verme
- Ürün başına not ("şekersiz" gibi) ve sipariş notu
- Siparişin durumunu canlı takip etme (Alındı → Hazırlanıyor → Hazır → Servis edildi) ve ödenecek toplamı görme
- "Garson çağır" ve "Hesap iste" butonları
- Menünün üstünde kafenin Instagram ve telefon düğmeleri (yönetici Ayarlar sekmesinden değiştirir)
- Anı duvarı: sayfanın sağ üstündeki kamera düğmesiyle müşteri fotoğraf bırakabilir (masa başına saatte 5 fotoğraf sınırı); yönetici Ayarlar sekmesinden siler. Ücretsiz Render planında yüklenen fotoğraflar yeniden yayında silinir.

**Personel paneli (`/panel.html`, tek giriş)**
Adres kökü (`/`) da buraya yönlenir. Mutfak, yönetim ve ayarlar tek sayfada beş sekmedir: Mutfak, Menü, Masalar ve QR, Rapor, Ayarlar. Personel yalnızca "Mutfak" ve "Ayarlar" sekmelerini (ayarlarda sadece kendi parolasını) görür; yönetici hepsini görür. Yetki kontrolü sunucuda da yapılır.

*Mutfak sekmesi (sipariş ve servis)*
- Siparişler durumlarına göre sütunlarda, 5 saniyede bir güncellenir
- Yeni sipariş veya çağrı gelince kısa bir sesli uyarı (kapatılabilir)
- 15 dakikayı geçen siparişler kırmızıyla işaretlenir
- Garson ve hesap çağrıları ekranın üstünde görünür

*Yönetici sekmeleri*
- Ürün ve kategori ekleme, düzenleme, "tükendi" olarak işaretleme
- Ürün fotoğrafı yükleme: fotoğraf tarayıcıda küçültülür, sunucuda gerçekten resim olup olmadığı kontrol edilir
- Masa ekleme, QR kod oluşturma ve yazdırma, QR kodu yenileme (QR sunucuda üretilir, internet gerekmez)
- Ayarlar: personel hesapları, parola sıfırlama, hesabı pasifleştirme; herkes kendi parolasını (mevcut parolayı bilerek) değiştirir
- İlk kurulum: sunucuda hiç hesap yokken panel "İlk kurulum" formunu gösterir; ilk yönetici parolasını sen tarayıcıda yazarsın
- Rapor sekmesinde gün ve duruma göre sipariş geçmişi
- Günlük rapor: ciro, tahsil edilen tutar, sipariş sayısı, ortalama tutar, en çok satanlar, saatlik satış

## Teknolojiler

- **Backend:** Python, FastAPI, SQLite (ORM olmadan, doğrudan SQL)
- **Kimlik doğrulama:** JWT, PBKDF2 ile parola özetleme, rol bazlı yetki (admin / staff)
- **Frontend:** HTML, CSS, JavaScript (framework yok)
- **Test:** pytest

## Kurulum

**Windows'ta en kolay yol:** Klasördeki `baslat.bat` dosyasına çift tıkla. İlk açılışta gerekli paketleri kurar, demo verisini oluşturur ve tarayıcıda uygulamayı açar. Python kurulu olmalı.

Elle kurmak istersen:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m app.seed               # demo menü, 6 masa ve iki hesap oluşturur
uvicorn app.main:app --reload
```

Ayarlar ortam değişkenleriyle değiştirilir (liste `.env.example` dosyasında). Örneğin kafenin adı için:

```bash
# Windows PowerShell:  $env:KAFE_NAME="Kahve Durağı"
# macOS / Linux:       export KAFE_NAME="Kahve Durağı"
```

Ardından:
- Ana sayfa: http://localhost:8000
- Personel paneli: http://localhost:8000/panel.html (yönetici: `admin` / `admin12345`, personel: `mutfak` / `mutfak12345`; yalnızca geliştirme ortamında)
- API belgeleri: http://localhost:8000/docs
- Müşteri menüsü: `python -m app.seed` çıktısındaki masa linkleri ya da paneldeki "Masalar ve QR" sekmesi

> Telefonla denemek için: bilgisayarın yerel IP'sini kullan (`uvicorn app.main:app --host 0.0.0.0`) ve `KAFE_PUBLIC_BASE_URL=http://192.168.x.x:8000` ayarla. Böylece QR kodlar telefondan açılabilir.

**Canlı demo:** https://kafe-qr-menu-74pw.onrender.com (yönetici `admin`, personel `mutfak`; ikisinin de parolası `1234567890`). Bu bir demo kurulumudur, içinde gerçek veri yoktur ve ücretsiz planda veriler her yayında sıfırlanır.

## Canlıya alma

GitHub ve Railway ile internette yayına alma adımları: [`docs/CANLIYA_ALMA.md`](docs/CANLIYA_ALMA.md)

Canlı ortamda (`KAFE_ENV=production`) uygulama eksik ya da güvensiz ayarla açılmaz; demo parolalar kullanılamaz.

## Testler

```bash
pytest
```

- `tests/test_orders.py`, `test_menu_tables.py`, `test_security_users.py`, `test_reports_requests.py`: iş kuralları (servis katmanı)
- `tests/test_api.py`: gerçek HTTP istekleriyle uçtan uca testler (giriş, yetki, hata kodları, işlemlerin geri alınması)
- `tests/test_images_migration.py`: fotoğraf doğrulama ve eski veritabanının otomatik güncellenmesi
- `tests/test_production.py`: canlı ortam ayar kontrolleri ve giriş deneme sınırı
- `tests/test_qrcode.py`: QR üretici (OpenCV kuruluysa üretilen kodu okutup içeriğini de doğrular)

## Proje yapısı

```
app/
  schema.sql            Veritabanı tabloları
  database.py           Bağlantı ve zaman yardımcıları
  security.py           Parola özetleme ve JWT
  errors.py             İş kuralı hataları
  models.py             İstek doğrulama şemaları (Pydantic)
  services/             İş mantığı: menü, masa, sipariş, çağrı, rapor, kullanıcı
  api/                  HTTP katmanı: müşteri, giriş, personel, yönetim
  qrcode_svg.py         Bağımlılıksız QR kod üretici (SVG)
  main.py               Uygulamanın kurulduğu yer
  seed.py               İlk kurulum verisi
  demo_images.py        Demo ürünlerin örnek görselleri
  rate_limit.py         Hatalı giriş denemesi sınırı
static/                 Müşteri menüsü, mutfak ekranı, yönetim paneli
tests/                  pytest testleri
docs/OGRENME_REHBERI.md Kodun adım adım açıklaması
docs/CANLIYA_ALMA.md    GitHub + Railway ile yayına alma
Procfile, railway.json  Sunucuda başlatma komutu
```

## Mimari kararlar

- **Katmanlı yapı:** `api/` sadece HTTP ile ilgilenir, `services/` iş kurallarını uygular. Servisler FastAPI'yi tanımadığı için web sunucusu olmadan test edilebilir.
- **Fiyat her zaman sunucudan:** Müşteri sadece ürün kimliği ve adet gönderir. Tutar veritabanındaki fiyatla hesaplanır.
- **Para kuruş cinsinden tam sayı:** Ondalık sayıların yuvarlama hataları önlenir.
- **Sipariş anında fiyat kopyalanır:** Menü fiyatı değişse ya da ürün silinse bile eski siparişler ve raporlar doğru kalır.
- **Durum makinesi:** Sipariş sadece izin verilen adımlarla ilerler (ör. iptal edilen sipariş geri gelmez).
- **Tahmin edilemeyen masa token'ı:** QR linkindeki rastgele değer sayesinde başka masa adına sipariş verilemez.
- **Açık işlem (transaction) sınırları:** Veri değiştiren her endpoint işini `with conn:` içinde yapar. Sipariş ve satırları ya birlikte kaydedilir ya hiç; cevap gönderilmeden önce kayıt tamamlanır.
- **Otomatik veritabanı göçü:** Yeni bir sütun gerektiğinde (ör. ürün fotoğrafı) uygulama açılırken eski veritabanını kendisi günceller; canlıdaki veriler korunur.
- **Güvenli dosya yükleme:** Fotoğrafın türü dosya adından değil içeriğinin ilk baytlarından anlaşılır; SVG/HTML gibi kod çalıştırabilen dosyalar kabul edilmez, dosyalar rastgele adla kaydedilir.
- **XSS koruması:** Müşteriden ve yöneticiden gelen tüm metinler ekrana basılmadan önce kaçırılır (`esc()`).

## Fotoğraflar

Canlı demodaki ürün fotoğrafları [Unsplash](https://unsplash.com) üzerinden, ücretsiz [Unsplash Lisansı](https://unsplash.com/license) ile kullanılmıştır. Fotoğraflar repoda değil, yönetim panelinden yüklenerek sunucunun kalıcı diskinde durur. Repodaki `static/img/demo` görselleri projeye özel çizimlerdir.

| Ürün | Fotoğraf |
|---|---|
| Türk Kahvesi | [Amanuel Kebede](https://unsplash.com/photos/pouring-coffee-from-a-traditional-jug-into-a-cup-v-NdnkoKEQs) |
| Filtre Kahve | [Behnam Norouzi](https://unsplash.com/photos/a-cup-of-coffee-sitting-on-top-of-a-coaster-R7wgD_g8zpU) |
| Latte | [tabitha turner](https://unsplash.com/photos/white-ceramic-cup-with-saucer-on-brown-wooden-table-3n3mPoGko8g) |
| Cappuccino | [Haberdoedas](https://unsplash.com/photos/a-white-cup-of-latte-with-latte-art-yVwtB6uOBRI) |
| Çay | [Atiyeh Fathi](https://unsplash.com/photos/a-glass-of-tea-on-a-saucer-zaqre_FfxZQ) |
| Ev Yapımı Limonata | [Laura Chouette](https://unsplash.com/photos/clear-drinking-glass-with-lemon-juice-g6eL7BIWiik) |
| Iced Latte | [Hannah Reid](https://unsplash.com/photos/iced-coffee-with-cinnamon-and-ice-cubes-LPDn9x-F6GM) |
| Ayran | [Mario Raj](https://unsplash.com/photos/milk-in-clear-drinking-glass-with-green-leaves-and-white-cream-0sz-sfC_ekc) |
| Hellimli Tost | [jack shingai](https://unsplash.com/photos/sandwich-with-vegetable-on-brown-wooden-table-hdhWH1xoYwM) |
| Kaşarlı Tost | [Asnim Ansari](https://unsplash.com/photos/two-slices-of-sandwich-on-brown-container-SqYmTDQYMjo) |
| Kahvaltı Tabağı | [Igor Sporynin](https://unsplash.com/photos/a-bowl-filled-with-different-types-of-food-on-a-table-64zZ_h_HCTs) |
| San Sebastian Cheesecake | [Luna Hu](https://unsplash.com/photos/a-cheesecake-on-a-wooden-cutting-board-with-a-knife-Qv86wgHErmc) |
| Sufle | [Max Griss](https://unsplash.com/photos/chocolate-cake-on-white-ceramic-plate-Pzjez86SsvQ) |
| Brownie | [Junel Mujar](https://unsplash.com/photos/chocolate-cake-with-white-ice-cream-on-white-ceramic-plate-Wq0tcKzIa0M) |

## Geliştirme fikirleri

- Polling yerine WebSocket ile anlık güncelleme
- Müşterinin henüz hazırlanmaya başlanmamış siparişini kendisinin iptal edebilmesi
- Çoklu dil (Türkçe / İngilizce menü)
- Ürün seçenekleri (boy, süt türü, ekstra shot)
- SQLAlchemy ve Alembic ile veritabanı göçleri, PostgreSQL desteği
- Docker ile paketleme

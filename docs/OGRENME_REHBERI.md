# Öğrenme Rehberi: Kafe QR Menü

Bu rehber projeyi **okuma sırasıyla** anlatır. Her adımın sonunda "Kendini test et" soruları var. Kuralın şu: bir adımın sorularını kendi cümlelerinle cevaplayamıyorsan sonraki adıma geçme. "Anlatamadığın kod, öğrenmediğin koddur."

Her adımdan sonra o kısmı kendin commit'le (aşağıda önerilen commit sırası var). GitHub geçmişin projeyi adım adım anladığını gösterir.

---

## 0. Büyük resim

Sistemde üç tür kullanıcı var:

| Kim | Nasıl girer | Ne yapar |
|---|---|---|
| Müşteri | Masadaki QR kod (hesap yok) | Menüye bakar, sipariş verir, garson çağırır |
| Personel (`staff`) | Kullanıcı adı + parola | Siparişleri ilerletir, çağrıları kapatır |
| Yönetici (`admin`) | Kullanıcı adı + parola | Menü, masa, personel, rapor |

Bir isteğin yolculuğu:

```
Tarayıcı (static/js)  →  api/ (HTTP, doğrulama, yetki)  →  services/ (iş kuralları)  →  SQLite
                      ←  JSON cevap                     ←  dict / hata               ←
```

**Neden katmanlara ayırdık?** `services/` FastAPI'yi hiç tanımaz. Bu sayede:
1. İş kurallarını web sunucusu açmadan test edebiliriz (`tests/test_orders.py` öyle çalışır).
2. Yarın FastAPI yerine başka bir çatıya geçsek sadece `api/` değişir.
3. Her dosyanın tek bir sorumluluğu olur, kod okunabilir kalır.

**Kendini test et**
- Müşterinin neden hesabı yok, onun yerine ne kullanılıyor?
- `services/orders.py` içinde neden hiç `HTTPException` yok?

---

## 1. Veritabanı şeması — `app/schema.sql`

Önce veriyi tasarlarız, kodu sonra yazarız. Tablolar:

- `users`: personel hesapları
- `categories` ve `menu_items`: menü (bire-çok ilişki: bir kategoride çok ürün)
- `cafe_tables`: masalar ve QR token'ları
- `orders` ve `order_items`: siparişler ve satırları (bire-çok)
- `service_requests`: garson ve hesap çağrıları

Önemli kararlar:

1. **`price_cents INTEGER`:** Python'da `0.1 + 0.2` sonucu `0.30000000000000004` olur. Parada bu kabul edilemez. 120,50 ₺ veritabanında `12050` olarak durur.
2. **`order_items` içinde `item_name` ve `unit_price_cents`:** Sipariş anındaki ad ve fiyat kopyalanır (snapshot). Latte'nin fiyatı yarın değişse bile dünkü fiş ve rapor değişmez.
3. **`ON DELETE SET NULL`:** Ürün silinirse eski sipariş satırı kalır, sadece ürünle bağı kopar.
4. **`ON DELETE RESTRICT`:** İçinde ürün olan kategori silinemez.
5. **`CHECK (status IN (...))`:** Veritabanı da yanlış durumu reddeder. Kod hata yapsa bile son savunma hattı.
6. **İndeksler:** Mutfak ekranı sürekli `status` ile, rapor `created_at` ile arama yapar. İndeks olmadan her seferinde tüm tablo taranır.

**Kendini test et**
- Fiyatı `REAL` (ondalık) tutsaydık ne olurdu? Bir örnekle anlat.
- `order_items` tablosunda ürün adını neden tekrar saklıyoruz? Bu "veri tekrarı" kötü bir şey değil mi?
- `cafe_tables.qr_token` neden `UNIQUE`?

---

## 2. Bağlantı — `app/database.py`

- `conn.row_factory = sqlite3.Row`: Satırlara `row[0]` yerine `row["name"]` ile erişiriz.
- `PRAGMA foreign_keys = ON`: SQLite'ta yabancı anahtar kontrolü **varsayılan olarak kapalıdır**. Bu satır olmasa var olmayan masaya sipariş eklenebilirdi.
- `check_same_thread=False`: FastAPI bir isteği farklı thread'lerde işleyebilir. Her istek kendi bağlantısını aldığı için güvenli.
- Zamanlar hep **UTC** ve aynı biçimde saklanır. Böylece metin karşılaştırması (`created_at >= ?`) doğru çalışır. Yerel saate çeviri sadece gösterirken ve raporda yapılır.

**Kendini test et**
- `PRAGMA foreign_keys = ON` satırını silersen hangi test bozulur? (İpucu: dene ve gör.)
- Neden zamanı Kıbrıs saatiyle değil UTC ile saklıyoruz?

---

## 3. Güvenlik — `app/security.py`

### Parolalar
Parola asla düz metin saklanmaz. `hash_password`:
1. 16 baytlık rastgele **tuz** (salt) üretir. Aynı parolayı kullanan iki kişinin özeti farklı olur.
2. PBKDF2 ile özeti **240.000 kez** hesaplar. Doğru parolayı giren için 0,1 saniye, milyonlarca deneme yapan saldırgan için yıllar.
3. Sonucu `algoritma$tekrar$tuz$özet` biçiminde saklar. Doğrularken tuzu buradan okuruz.

`hmac.compare_digest`: Normal `==` ilk farklı karakterde durur. Saldırgan cevap süresini ölçerek kaç karakteri doğru bildiğini tahmin edebilir. Bu fonksiyon her zaman aynı sürede çalışır.

### JWT
Giriş yapan personel bir token alır: `header.payload.imza`. İçeriği herkes okuyabilir (şifreli değil!), ama sunucunun gizli anahtarı olmadan **değiştirilemez**: değiştirilirse imza tutmaz. Bu yüzden token'a parola gibi gizli bilgi konmaz.

**Kendini test et**
- Tuz olmasaydı hangi saldırı kolaylaşırdı?
- JWT'nin içini herkes okuyabiliyorsa neden güvenli sayılıyor?
- `deps.py` içinde token geçerli olsa bile kullanıcıyı neden veritabanından tekrar kontrol ediyoruz?

---

## 4. İş kuralları — `app/services/`

Okuma sırası: `menu.py` → `tables.py` → `orders.py` → `service_requests.py` → `reports.py` → `users.py`

### `menu.py`
- `get_public_menu`: Her kategori için ayrı sorgu atsaydık 10 kategoride 11 sorgu olurdu (**N+1 problemi**). Tek `JOIN` sorgusuyla hepsini alıp Python'da grupluyoruz.
- `update_item(**fields)`: Sadece gönderilen alanları değiştirir (kısmi güncelleme). Bilinmeyen alan gelirse reddeder.

### `tables.py`
- `secrets.token_urlsafe`: Tahmin edilemeyen token. `random` modülü güvenlik için **kullanılmaz**, çünkü tahmin edilebilir.
- `regenerate_token`: QR kod fotoğraflanıp kötüye kullanılırsa eski link iptal edilir.

### `orders.py` (projenin kalbi)
- **Fiyat istemciden alınmaz.** Müşterinin tarayıcısı istediği fiyatı gönderebilir. `test_client_cannot_send_its_own_price` testi bunu kanıtlar.
- Ürünler tek sorguda çekilir: `WHERE id IN (?,?,?)`. `?` işaretleri SQL injection'a karşı korur. Değeri asla string birleştirerek SQL'e koymayız.
- **Durum makinesi** (`ALLOWED_TRANSITIONS`): Hangi durumdan hangisine geçilebileceği tek bir sözlükte. Kural değişirse tek yer değişir.
- `get_order_for_table`: Başka masanın siparişi sorulursa "yetkin yok" değil "bulunamadı" deriz. Siparişin var olduğu bilgisini bile sızdırmayız.
- **Commit yok:** Servis fonksiyonu kaydetme kararını vermez. Çağıran endpoint işi `with conn:` bloğu içinde yapar; böylece sipariş ve satırları ya birlikte kaydedilir ya hiç (6. adıma bak).

### `service_requests.py`
- **Idempotent:** Müşteri butona 5 kez basarsa tek çağrı açılır.

### `reports.py`
- "Bugün" kafenin yerel saatine göre hesaplanır. Yerel günün başı ve sonu UTC'ye çevrilip o aralıkta sorgu yapılır. Test: gece 00:30'daki sipariş ertesi güne yazılır.
- En çok satanlarda gruplamayı SQL yapar (`GROUP BY`), saatlik dağılımı Python yapar. İkisini de görmen için bilerek farklı yazıldı.

**Kendini test et**
- Bir saldırgan `{"menu_item_id": 3, "quantity": 1, "price_cents": 1}` gönderirse ne olur? Hangi satır bunu engelliyor?
- `ready` durumundaki sipariş neden iptal edilemiyor? Bu kuralı değiştirmek için neyi değiştirirsin?
- `f"... IN ({placeholders})"` bir f-string. Bu SQL injection'a açık değil mi? Neden?
- N+1 problemi nedir? Projede nerede önlendi?

---

## 5. Doğrulama — `app/models.py`

Pydantic, gelen JSON'u bu sınıflara göre kontrol eder. `quantity: "iki"` gelirse istek bizim koda ulaşmadan **422** ile reddedilir.

Dikkat: `OrderIn` içinde fiyat alanı **yok**. İstemci fazladan alan gönderse bile Pydantic onu atar.

İki katmanlı doğrulama var:
- `models.py`: Biçim kontrolü (tip doğru mu, uzunluk uygun mu?)
- `services/`: İş kuralı kontrolü (ürün var mı, tükendi mi, bu durum geçişi geçerli mi?)

**Kendini test et**
- 422 ile 400 arasındaki fark ne? Projede hangisi nerede üretiliyor?

---

## 6. HTTP katmanı — `app/api/` ve `app/main.py`

### `deps.py`
- `get_db`: Her istek için ayrı bir bağlantı açar. `yield`'den önceki kısım istekten önce, `finally` kısmı istek bittikten sonra çalışır ve bağlantıyı kapatır.
- **İşlem (transaction) sınırı:** Veri değiştiren endpoint'ler işini `with conn:` bloğu içinde yapar. Blok hatasız biterse `commit`, hata çıkarsa `rollback` olur. Sipariş eklendikten sonra satırlar yazılırken bir hata çıksa bile yarım sipariş kalmaz.
- Neden commit'i `get_db` içinde yapmıyoruz? FastAPI'nin bazı sürümlerinde `yield` sonrası kod cevap **gönderildikten sonra** çalışır. O zaman müşteri "sipariş alındı" cevabını alır ama kayıt henüz yapılmamış olabilir. `with conn:` ile kayıt, cevap gitmeden önce kesinleşir (`test_order_is_saved_before_response`).
- `get_current_user`: `Authorization: Bearer <token>` başlığını okur ve doğrular.
- `require_admin`: **401** "kim olduğunu bilmiyorum", **403** "biliyorum ama yetkin yok".

### Router'lar
- `public.py`: Müşteri. Her istekte önce token'dan masa bulunur.
- `auth.py`: Giriş, ilk kurulum (`/setup`: hiç hesap yokken ve doğru kurulum koduyla, tek SQL komutuyla, yarış durumuna karşı) ve kendi parolanı değiştirme. Giriş. "Kullanıcı yok" ve "parola yanlış" için **aynı mesaj** verilir, böylece hangi kullanıcı adlarının var olduğu sızmaz.
- `staff.py`: `dependencies=[Depends(get_current_user)]` ile tüm yollar girişe bağlanır.
- `admin.py`: Aynı şekilde `require_admin`.

### `main.py`
- `create_app()`: Uygulama fabrikası. Testler kendi geçici veritabanıyla yeni bir uygulama kurabilir.
- `exception_handler(AppError)`: Servislerin fırlattığı hataları HTTP koduna çevirir (`NotFoundError` → 404, `BusinessRuleError` → 400, `ConflictError` → 409).
- `StaticFiles` en sona eklenir: Önce `/api/...` yolları eşleşsin.

**Kendini test et**
- Personel token'ıyla `/api/admin/items` çağrılırsa hangi fonksiyon, hangi kodu döndürür?
- `public.py` içindeki `with conn:` satırını kaldırırsan sipariş kaydedilir mi? Hangi test bunu yakalar?
- `/docs` sayfasını aç. Bu sayfayı kim üretti, sen mi yazdın?

---

## 7. Arayüz — `static/`

- `common.js`: `api()` fonksiyonu `fetch`'i sarar; token ekler, hataları anlamlı mesaja çevirir. `esc()` **XSS** koruması yapar: müşteri notuna `<script>` yazılırsa mutfak ekranında kod olarak çalışmaz, düz metin görünür.
- `menu.js`: Sepet bir `Map` (ürün id → `{qty, note}`). Ekrandaki toplam sadece gösterim içindir, gerçek tutarı sunucu hesaplar. Sipariş durumu 5 saniyede bir sorulur (**polling**). Menü yenilenince artık satışta olmayan ürünler sepetten çıkarılır.
- `panel.html` + `panel.js`: Personelin tek giriş sayfası. Giriş, ilk kurulum formu, sekmeler ve "Hesabım" burada. Sekmeler role göre gizlenir; ama **asıl yetki kontrolü sunucudadır** (gizlemek güvenlik değil, düzen içindir). `kitchen.html` ve `admin.html` eski adresler için panele yönlendirir.
- `board.js` (eski `kitchen.js`): Siparişleri durumlarına göre sütunlara dağıtır. Butonlar tek bir dinleyiciyle yönetilir (**event delegation**): her butona ayrı dinleyici eklemek yerine `document`'e bir tane. Yeni bir sipariş ya da çağrı geldiğinde Web Audio API ile kısa bir ses çalınır.
- `manage.js` (eski `admin.js`): Yönetici sekmelerinin içeriği: formlar, sipariş geçmişi. QR görüntüleri sunucudan SVG olarak gelir (`app/qrcode_svg.py`).

> `app/qrcode_svg.py` projenin ana konusu dışında; QR standardının küçük bir uygulaması. Önce "kara kutu" gibi kullanman yeterli: `qr_svg(link)` bir SVG metni döner. Merak edersen dosyanın başındaki 4 adımlık özeti oku.

**Kendini test et**
- `esc()` fonksiyonunu kaldırırsan hangi saldırı mümkün olur? Mutfak ekranında nasıl görünür?
- Polling'in dezavantajı ne? WebSocket bunu nasıl çözer?
- "Siparişi gönder" butonu neden gönderim sırasında `disabled` yapılıyor?

---

## 8. Testler — `tests/`

```bash
pytest -v
```

- `conftest.py`: Her test için **bellekte** sıfırdan bir veritabanı (`:memory:`). Testler birbirini etkilemez.
- `@pytest.mark.parametrize`: Aynı testi farklı girdilerle çalıştırır.
- `test_api.py`: Gerçek HTTP istekleriyle uçtan uca test.

**Alıştırma:** Bir kuralı bilerek boz (ör. `ALLOWED_TRANSITIONS`'ta `ready` durumuna `"cancelled"` ekle) ve hangi testin kırıldığını gör. Sonra geri al.

---

## 8.5 Fotoğraflar ve veritabanı göçü

- `app/services/images.py`: Yüklenen dosyanın türüne **içeriğinin ilk baytlarına** bakarak karar verir (JPEG `FF D8 FF`, PNG `89 50 4E 47` ...). Dosya adına güvenilmez; "foto.jpg" adında bir SVG, içine yazılmış kodu tarayıcıda çalıştırabilir.
- Dosyalar `secrets.token_hex` ile rastgele adla, veritabanıyla aynı kalıcı diskte (`/data/uploads`) saklanır.
- `app/database.py` içindeki `migrate`: Canlıdaki veritabanı fotoğraf özelliğinden önce oluşturuldu. `CREATE TABLE IF NOT EXISTS` var olan tabloya sütun eklemediği için eksik `image` sütunu `ALTER TABLE` ile eklenir. Her adım "zaten yapıldı mı?" diye kontrol ettiği için her açılışta güvenle çalışır.

**Kendini test et**
- Neden dosya türünü uzantıdan değil içerikten anlıyoruz?
- `migrate` fonksiyonu iki kez çalışırsa ne olur? Hangi test bunu kontrol ediyor?

## 9. Kendin ekle (sırayla zorlaşır)

1. **Kolay:** Ürünlere `is_featured` (öne çıkan) alanı ekle; menüde en üstte gösterilsin. (schema → service → model → admin arayüzü → test)
2. **Orta:** Müşteri, durumu `received` olan siparişini kendisi iptal edebilsin. Yeni endpoint + test.
3. **Orta:** Raporlara "son 7 gün" özeti ekle.
4. **Zor:** Mutfak ekranındaki polling'i WebSocket ile değiştir.
5. **Zor:** sqlite3 yerine SQLAlchemy'ye geç. Hangi kodun azaldığını, hangisinin "gizlendiğini" not al.

---

## Önerilen commit sırası

Her adımı anladıktan sonra kendin commit'le:

1. `Veritabanı şemasını ekle` (schema.sql, database.py)
2. `Parola özetleme ve JWT ekle` (security.py + test)
3. `Menü ve masa servislerini ekle` (+ testler)
4. `Sipariş servisi ve durum makinesini ekle` (+ testler)
5. `Çağrı ve rapor servislerini ekle` (+ testler)
6. `FastAPI katmanını ekle` (models, api/, main.py, test_api.py)
7. `Müşteri menüsü arayüzünü ekle`
8. `Mutfak ekranını ekle`
9. `Yönetim panelini ve QR üreticiyi ekle`
10. `README ve demo verisi ekle`

## Ayarlar

Ayarlar ortam değişkenlerinden okunur (`.env.example` dosyasında liste var). Uygulama `.env` dosyasını kendisi okumaz; değerleri terminalde ayarlarsın:

```bash
# Windows PowerShell
$env:KAFE_SECRET_KEY="uzun-rastgele-bir-deger"
# macOS / Linux
export KAFE_SECRET_KEY="uzun-rastgele-bir-deger"
```

Rastgele anahtar üretmek için: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

# Canlıya Alma (Deploy) Rehberi

Bu rehber uygulamayı internette 7/24 açık bir adrese taşır. Akış şöyle:

```
Bilgisayarın  --git push-->  GitHub  --otomatik-->  Railway (sunucu)  <--  müşterinin telefonu
```

GitHub'a her `git push` yaptığında Railway yeni kodu alıp uygulamayı kendiliğinden yeniden başlatır.

## Neden Railway?

Uygulama verileri SQLite dosyasında (`kafe.db`) tutuyor. Bu dosyanın sunucu yeniden başladığında **silinmeyen** bir diskte durması gerekir.

- **Railway:** Ücretsiz planda da küçük bir kalıcı disk (volume) var. Hobby planı ayda 5 dolar.
- **Render:** Ücretsiz planda kalıcı disk yok; her uyku/yeniden başlatmada veritabanı silinir. Kalıcı disk sadece ücretli planda.

Fiyatlar zamanla değişebilir; başlamadan önce sitelerinden kontrol et.

---

## 1. Kodu GitHub'a yükle

Proje klasöründe bir terminal aç:

```bash
git init
git add .
git commit -m "Kafe QR menü ve sipariş sistemi"
git branch -M main
git remote add origin https://github.com/furkaneneskum/kafe-qr-menu.git
git push -u origin main
```

(Önce GitHub'da `kafe-qr-menu` adında boş bir repo oluştur. README ekleme seçeneğini işaretleme.)

`.gitignore` sayesinde `kafe.db`, `.venv` ve `.env` dosyaları GitHub'a **gitmez**. Gizli bilgiler hiçbir zaman repoya konmaz.

## 2. Railway'de projeyi oluştur

1. railway.com adresinde GitHub hesabınla giriş yap.
2. **New Project → Deploy from GitHub repo** seç ve `kafe-qr-menu` reposunu seç.
3. Railway `requirements.txt` dosyasını görüp Python projesi olduğunu anlar. Başlatma komutu `railway.json` dosyasında hazır:
   - önce `python -m app.seed` (ilk açılışta hesapları, örnek menüyü ve masaları oluşturur; sonraki açılışlarda hiçbir şeye dokunmaz),
   - sonra `uvicorn` ile sunucuyu başlatır.

## 3. Kalıcı disk (volume) ekle

Servisin üzerinde **sağ tık → Attach Volume** (ya da servis ayarlarından Volume ekle). **Mount path: `/data`**

Veritabanı bu diskte duracak, böylece her yeni sürümde veriler korunur.

## 4. Ortam değişkenlerini gir

Servisin **Variables** sekmesine şunları ekle:

| Değişken | Değer |
|---|---|
| `KAFE_ENV` | `production` |
| `KAFE_NAME` | Kafenin adı, ör. `Kahve Durağı` |
| `KAFE_DB_PATH` | `/data/kafe.db` |
| `KAFE_SECRET_KEY` | Uzun rastgele bir değer (aşağıda nasıl üretileceği var) |
| `KAFE_SETUP_CODE` | Kendi belirlediğin kurulum kodu (en az 8 karakter). Yalnızca ilk yönetici hesabını açarken kullanılır. |
| `KAFE_PUBLIC_BASE_URL` | Uygulamanın adresi, ör. `https://kafe-qr-menu-production.up.railway.app` (5. adımda alacaksın) |

Rastgele gizli anahtar üretmek için bilgisayarında:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

> `KAFE_ENV=production` olduğunda uygulama eksik ya da güvensiz ayarla **açılmaz** (ör. gizli anahtar kısaysa, adres https değilse, demo parolalar kullanılıyorsa). Railway'deki "Deploy Logs" ekranında hangi ayarın eksik olduğu yazar.

## 5. Adres al

**Settings → Networking → Generate Domain** ile `...up.railway.app` adresi oluşur. Bu adresi `KAFE_PUBLIC_BASE_URL` değişkenine yaz (sonunda `/` olmadan). Railway uygulamayı kendiliğinden yeniden başlatır.

Kontrol: `https://ADRESIN/api/health` adresi `{"status":"ok"}` döndürmeli.

## 6. Kendi alan adın (isteğe bağlı)

`menu.kafeadi.com` gibi bir adres istersen:

1. Bir alan adı satın al (ör. Cloudflare, Namecheap, isimtescil).
2. Railway'de **Settings → Networking → Custom Domain** kısmına `menu.kafeadi.com` yaz.
3. Railway'in verdiği CNAME kaydını alan adını aldığın yerin DNS ayarlarına ekle. HTTPS sertifikası otomatik gelir.
4. `KAFE_PUBLIC_BASE_URL` değerini `https://menu.kafeadi.com` yap.

## 7. QR kodları yazdır

Yönetim paneli → **Masalar ve QR** → **QR kodları yazdır**. QR'lar `KAFE_PUBLIC_BASE_URL` adresine göre üretilir. Adres değişirse QR'ları yeniden yazdırman gerekir. Bu yüzden önce adresi kesinleştir, sonra yazdır.

---

## Güncelleme yapmak

Kodda değişiklik yaptıktan sonra:

```bash
pytest                 # önce testler geçmeli
git add .
git commit -m "Ne değiştiğini anlatan kısa bir mesaj"
git push
```

Railway yeni sürümü birkaç dakika içinde yayına alır. Veriler kalıcı diskte olduğu için kaybolmaz.

## Yedekleme

Veritabanı tek bir dosya: `/data/kafe.db`. Gerçek bir kafede düzenli yedek almak önemlidir. Railway'in volume yedekleme seçeneklerine bak ya da belirli aralıklarla dosyayı indir.

## Güvenlik kontrol listesi

- [ ] `KAFE_SECRET_KEY` uzun ve rastgele, başka hiçbir yerde yazılı değil
- [ ] Yönetici ve mutfak parolaları güçlü, demo parolalar kullanılmıyor
- [ ] `.env` ve `kafe.db` GitHub'da yok (`.gitignore`)
- [ ] Adres `https://` ile başlıyor
- [ ] Çok fazla hatalı giriş denemesi 5 dakika engelleniyor (kodda hazır)


## İlk yönetici hesabı ve parola kurtarma

**İlk kurulum:** Uygulama ilk kez açıldığında hiç hesap yoktur. `https://<adresin>/panel.html` sayfası "İlk kurulum" formunu gösterir. `KAFE_SETUP_CODE` değerini, istediğin kullanıcı adını ve parolanı yazarsın. Parola yalnızca tarayıcında yazılır; Railway'e ya da sohbete yazman gerekmez. Hesap açıldıktan sonra form bir daha görünmez ve kod işe yaramaz. İstersen `KAFE_SETUP_CODE` değişkenini silebilirsin. Personel hesaplarını panelde **Personel** sekmesinden açarsın.

**Eski yöntem (isteğe bağlı):** `KAFE_ADMIN_PASSWORD` ve `KAFE_STAFF_PASSWORD` birlikte (en az 10 karakter) verilirse uygulama ilk açılışta `admin` ve `mutfak` hesaplarını bunlarla oluşturur. Bu değişkenler yalnızca ilk açılışta okunur; sonradan değiştirmek parolayı değiştirmez. Parolayı panelde **Hesabım** sekmesinden değiştir.

**Parolamı unuttum:** Yönetici başka bir yöneticinin ya da personelin parolasını panelde **Personel → Parola değiştir** ile sıfırlar. Tek yönetici parolasını unuttuysa Railway'de iki geçici değişken ekle: `KAFE_RESET_USER` (kullanıcı adı) ve `KAFE_RESET_PASSWORD` (yeni parola, en az 10 karakter). Deploy et, giriş yapabildiğini gör, sonra iki değişkeni de sil ve yeniden deploy et. Silmezsen parola her açılışta bu değere geri yazılır.

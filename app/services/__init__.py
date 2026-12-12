"""İş mantığı (servis) katmanı.

Buradaki fonksiyonlar HTTP'den habersizdir: bir veritabanı bağlantısı alır,
kuralları uygular, sonuç döner ya da errors.py'deki bir hatayı fırlatır.
Commit/rollback kararı çağırana (API katmanında her istek için bir kez) aittir.
"""

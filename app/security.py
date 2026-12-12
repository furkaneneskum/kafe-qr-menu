"""Parola saklama ve giriş token'ları (JWT)."""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

ALGORITHM = "HS256"


# --- Parolalar ---------------------------------------------------------------
# Parolayı düz metin olarak saklamak yerine "tuzlu ve yavaş" bir özetini saklarız.
#   * Tuz (salt): her kullanıcıya özel rastgele değer. Aynı parolayı kullanan iki
#     kişinin özeti farklı olur, hazır tablolarla (rainbow table) kırılamaz.
#   * Yavaşlık (iterations): özet yüz binlerce kez hesaplanır. Doğru parolayı
#     girene fark etmez, milyonlarca deneme yapan saldırganı çok yavaşlatır.

def hash_password(password: str, iterations: int) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    salt = base64.b64decode(salt_b64)
    expected = base64.b64decode(digest_b64)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations))
    # compare_digest karşılaştırmayı her zaman aynı sürede yapar; böylece cevap
    # süresine bakarak parolanın kaçıncı karakterde yanlış olduğu anlaşılamaz.
    return hmac.compare_digest(actual, expected)


# --- JWT ---------------------------------------------------------------------
# Giriş yapan personel bir token alır ve sonraki her istekte bunu
# "Authorization: Bearer <token>" başlığıyla gönderir. Token sunucunun gizli
# anahtarıyla imzalıdır: içeriği okunabilir ama değiştirilirse imza tutmaz.

def create_access_token(user_id: int, role: str, secret_key: str, minutes: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str, secret_key: str) -> dict | None:
    """Geçerliyse token içeriğini, değilse (süresi dolmuş, sahte) None döner."""
    try:
        return jwt.decode(token, secret_key, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None

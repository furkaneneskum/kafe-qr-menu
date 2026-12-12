"""Bağımlılıklar (dependencies).

FastAPI'de bir endpoint parametresine Depends(...) yazınca, FastAPI o
fonksiyonu istekten önce çalıştırır ve sonucunu parametreye koyar.
Veritabanı bağlantısı ve "giriş yapmış kullanıcı" böyle sağlanır.
"""

import sqlite3
from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.database import connect
from app.errors import NotFoundError
from app.security import decode_access_token
from app.services import users

bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """Her istek için ayrı bir veritabanı bağlantısı.

    yield'den önceki kısım istekten ÖNCE, finally kısmı istek bittikten SONRA
    çalışır. Kaydetme (commit) burada yapılmaz: veri değiştiren her endpoint
    kendi işini "with conn:" bloğu içinde yapar. Blok hatasız biterse
    değişiklikler kaydedilir, hata olursa hepsi geri alınır. Böylece cevap
    müşteriye gitmeden önce veri kesinlikle kaydedilmiş olur.
    """
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()  # commit edilmemiş değişiklik varsa atılır


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Giriş yapmanız gerekiyor.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    payload = decode_access_token(credentials.credentials, settings.secret_key)
    if payload is None:
        raise unauthorized
    # Token geçerli olsa bile kullanıcı sonradan pasifleştirilmiş olabilir:
    # her istekte veritabanından güncel durumu kontrol ediyoruz.
    try:
        user = users.get_user(conn, int(payload["sub"]))
    except NotFoundError:
        raise unauthorized
    if not user["is_active"]:
        raise unauthorized
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    # 401 = "kim olduğunu bilmiyorum", 403 = "kim olduğunu biliyorum ama yetkin yok".
    if user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bu işlem için yönetici yetkisi gerekir.")
    return user
